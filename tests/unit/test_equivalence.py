from __future__ import annotations

import json
import shutil
import unittest
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fpl26_agent.types import (
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
from fpl26_agent.recipes.base import RecipeScopeKind, stable_scope_digest
from fpl26_agent.validation.equivalence import (
    LogicalFingerprintError,
    OfficialLogicalFingerprintCache,
    build_logical_fingerprint,
    canonicalize_edif_text,
    certificate_required,
    compare_exact_logical_hash,
    evaluate_equivalence,
    not_run,
    physical_only_required,
)
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.recipe_certificates import replication_certificate_digest
from tests.p6_replication_fixtures import replication_certificate, write_checkpoint_pair


class FakeVivadoEdifSession:
    def __init__(
        self,
        edif_by_checkpoint: dict[str, str],
        *,
        current_edif: str | None = None,
    ) -> None:
        self.edif_by_checkpoint = edif_by_checkpoint
        self.current_edif = current_edif
        self.calls: list[tuple[Path, Path]] = []
        self.current_calls: list[Path] = []

    def write_logical_edif(
        self,
        checkpoint_path: str | Path,
        edif_path: str | Path,
    ) -> None:
        checkpoint = Path(checkpoint_path)
        destination = Path(edif_path)
        self.calls.append((checkpoint, destination))
        destination.write_text(
            self.edif_by_checkpoint[str(checkpoint)],
            encoding="utf-8",
            newline="\n",
        )

    def write_logical_edif_current(self, edif_path: str | Path) -> None:
        if self.current_edif is None:
            raise RuntimeError("current EDIF unavailable")
        destination = Path(edif_path)
        self.current_calls.append(destination)
        destination.write_text(self.current_edif, encoding="utf-8", newline="\n")


class CurrentClobberingVivadoEdifSession(FakeVivadoEdifSession):
    def write_logical_edif(
        self,
        checkpoint_path: str | Path,
        edif_path: str | Path,
    ) -> None:
        super().write_logical_edif(checkpoint_path, edif_path)
        self.current_edif = self.edif_by_checkpoint[str(Path(checkpoint_path))]


class FailingVivadoEdifSession:
    def write_logical_edif(
        self,
        checkpoint_path: str | Path,
        edif_path: str | Path,
    ) -> None:
        raise RuntimeError("export failed")


class SilentVivadoEdifSession:
    def write_logical_edif(
        self,
        checkpoint_path: str | Path,
        edif_path: str | Path,
    ) -> None:
        return None


@contextmanager
def repo_temp_dir() -> Iterator[str]:
    root = Path.cwd() / "tests" / "unit" / "work" / f"equivalence_{uuid.uuid4().hex}"
    root.mkdir(parents=True, exist_ok=False)
    try:
        yield str(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)


class EquivalencePlaceholderTests(unittest.TestCase):
    def test_not_run_placeholder(self) -> None:
        result = not_run()

        self.assertFalse(result.required)
        self.assertEqual(result.mode, EquivalenceMode.NOT_RUN)
        self.assertIsNone(result.ok)
        self.assertEqual(result.outcome, EquivalenceOutcome.NOT_RUN)

    def test_physical_only_placeholder_requires_exact_hash_later(self) -> None:
        result = physical_only_required()

        self.assertTrue(result.required)
        self.assertEqual(result.mode, EquivalenceMode.EXACT_LOGICAL_HASH)
        self.assertIsNone(result.ok)
        self.assertEqual(result.outcome, EquivalenceOutcome.PHYSICAL_ONLY_REQUIRED)

    def test_certificate_placeholder_requires_recipe_certificate_later(self) -> None:
        result = certificate_required()

        self.assertTrue(result.required)
        self.assertEqual(result.mode, EquivalenceMode.RECIPE_CERTIFICATE)
        self.assertIsNone(result.ok)
        self.assertEqual(result.outcome, EquivalenceOutcome.CERTIFICATE_REQUIRED)

    def test_equivalence_result_serializes_exact_hash_pass(self) -> None:
        result = EquivalenceResult(
            candidate_id="candidate-0001",
            iteration=1,
            action_id="test.validation_action",
            required=True,
            mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            ok=True,
            outcome=EquivalenceOutcome.PASS,
            artifact_path=Path("artifacts/equivalence/bench/run/candidate-0001.json"),
            failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
            before_logical_fingerprint="logical:aaa",
            after_logical_fingerprint="logical:aaa",
        )

        serialized = result.to_dict()

        self.assertEqual(serialized["mode"], "EXACT_LOGICAL_HASH")
        self.assertTrue(serialized["ok"])
        self.assertEqual(serialized["failure_reason_code"], "logical_hash_match")
        self.assertEqual(serialized["before_logical_fingerprint"], "logical:aaa")

    def test_not_required_equivalence_result_uses_stable_reason_code(self) -> None:
        result = EquivalenceResult.not_required(
            candidate_id="baseline",
            iteration=0,
            action_id="baseline",
        )

        serialized = result.to_dict()

        self.assertFalse(serialized["required"])
        self.assertEqual(serialized["mode"], "NOT_RUN")
        self.assertEqual(serialized["failure_reason_code"], "not_required")


class LogicalFingerprintTests(unittest.TestCase):
    def test_canonicalize_edif_ignores_whitespace_outside_strings(self) -> None:
        left = '(edif top (cell LUT6 (property INIT (string "64\'hA A"))))'
        right = " ( edif   top\n(cell LUT6\t(property INIT (string \"64'hA A\")))) "

        self.assertEqual(canonicalize_edif_text(left), canonicalize_edif_text(right))

    def test_canonicalize_edif_removes_writer_status_metadata(self) -> None:
        left = (
            "(edif top "
            "(status (written (timeStamp 2026 5 3 20 0 0))) "
            "(cell U0))"
        )
        right = (
            "(edif top "
            "(status (written (timeStamp 2026 5 3 20 1 0))) "
            "(cell U0))"
        )

        self.assertEqual(canonicalize_edif_text(left), canonicalize_edif_text(right))

    def test_canonicalize_edif_removes_non_logical_metadata_properties(self) -> None:
        left = (
            "(edif top "
            "(comment \"generated by Vivado\") "
            "(cell U0 "
            "(property INIT (string \"64'hF0\")) "
            "(property OPT_MODIFIED (string \"SYNTH\")) "
            "(property SOFT_HLUTNM (string \"soft_lutpair0\")) "
            "(property PART (string \"xcvu9p\"))))"
        )
        right = (
            "(edif top "
            "(comment \"generated later\") "
            "(cell U0 "
            "(property INIT (string \"64'hF0\")) "
            "(property PHYS_OPT_MODIFIED (string \"PLACEMENT_OPT\")) "
            "(property PHYS_OPT_SKIPPED (string \"ROUTING_OPT\")) "
            "(property LOC (string \"SLICE_X1Y2\")) "
            "(property X_INTERFACE_INFO (string \"metadata\"))))"
        )

        self.assertEqual(canonicalize_edif_text(left), canonicalize_edif_text(right))

    def test_canonicalize_edif_normalizes_scalarized_bus_portrefs(self) -> None:
        scalarized = (
            "(edif top (library work (cell top (view netlist "
            "(interface "
            "(port (rename data_out_reg[63] \"data_out_reg[63]\") (direction OUTPUT)) "
            "(port (rename data_out_reg[62] \"data_out_reg[62]\") (direction OUTPUT))) "
            "(contents "
            "(net n63 (joined (portRef (rename data_out_reg[63] \"data_out_reg[63]\")))) "
            "(net n62 (joined (portRef (rename data_out_reg[62] \"data_out_reg[62]\")))))))))"
        )
        arrayed = (
            "(edif top (library work (cell top (view netlist "
            "(interface "
            "(port (array (rename data_out_reg \"data_out_reg[63:62]\") 2) (direction OUTPUT))) "
            "(contents "
            "(net n63 (joined (portRef (member data_out_reg 0)))) "
            "(net n62 (joined (portRef (member data_out_reg 1)))))))))"
        )

        self.assertEqual(
            canonicalize_edif_text(scalarized),
            canonicalize_edif_text(arrayed),
        )

    def test_canonicalize_edif_preserves_interface_port_direction(self) -> None:
        output_port = _top_edif_with_interface(
            "(port A (direction OUTPUT))",
            "(net n (joined (portRef A)))",
        )
        input_port = _top_edif_with_interface(
            "(port A (direction INPUT))",
            "(net n (joined (portRef A)))",
        )

        self.assertNotEqual(
            canonicalize_edif_text(output_port),
            canonicalize_edif_text(input_port),
        )

    def test_canonicalize_edif_preserves_added_interface_ports(self) -> None:
        one_port = _top_edif_with_interface(
            "(port A (direction OUTPUT))",
            "(net n (joined (portRef A)))",
        )
        extra_port = _top_edif_with_interface(
            "(port A (direction OUTPUT)) (port B (direction INPUT))",
            "(net n (joined (portRef A)))",
        )

        self.assertNotEqual(
            canonicalize_edif_text(one_port),
            canonicalize_edif_text(extra_port),
        )

    def test_canonicalize_edif_preserves_interface_port_rename(self) -> None:
        original = _top_edif_with_interface(
            "(port A (direction OUTPUT))",
            "(net n (joined (portRef A)))",
        )
        renamed = _top_edif_with_interface(
            "(port (rename A \"A_renamed\") (direction OUTPUT))",
            "(net n (joined (portRef A)))",
        )

        self.assertNotEqual(
            canonicalize_edif_text(original),
            canonicalize_edif_text(renamed),
        )

    def test_canonicalize_edif_preserves_logical_interface_properties(self) -> None:
        low = _top_edif_with_interface(
            "(port A (direction OUTPUT) (property INIT (string \"0\")))",
            "(net n (joined (portRef A)))",
        )
        high = _top_edif_with_interface(
            "(port A (direction OUTPUT) (property INIT (string \"1\")))",
            "(net n (joined (portRef A)))",
        )

        self.assertNotEqual(
            canonicalize_edif_text(low),
            canonicalize_edif_text(high),
        )

    def test_exact_logical_hash_passes_for_same_logical_edif(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            session = FakeVivadoEdifSession(
                {
                    str(before): "(edif top (cell U0 (property INIT (string \"1\"))))",
                    str(after): " ( edif top\n(cell U0 (property INIT (string \"1\")))) ",
                }
            )

            result = compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0001",
                iteration=1,
                action_id="test.validation_action",
            )

            self.assertTrue(result.ok)
            self.assertEqual(result.outcome, EquivalenceOutcome.PASS)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.LOGICAL_HASH_MATCH,
            )
            self.assertEqual(
                result.before_logical_fingerprint,
                result.after_logical_fingerprint,
            )
            self.assertTrue(Path(result.artifact_path or "").exists())
            self.assertEqual([call[0] for call in session.calls], [before, after])

    def test_exact_logical_hash_fails_for_different_logical_edif(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            session = FakeVivadoEdifSession(
                {
                    str(before): "(edif top (cell U0 (property INIT (string \"1\"))))",
                    str(after): "(edif top (cell U0 (property INIT (string \"0\"))))",
                }
            )

            result = evaluate_equivalence(
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0002",
                iteration=2,
                action_id="test.validation_action",
            )

            self.assertFalse(result.ok)
            self.assertEqual(result.outcome, EquivalenceOutcome.FAIL)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.LOGICAL_HASH_MISMATCH,
            )
            self.assertNotEqual(
                result.before_logical_fingerprint,
                result.after_logical_fingerprint,
            )

    def test_exact_logical_hash_can_export_after_from_current_design(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            before.write_text("official-bytes", encoding="utf-8")
            after.write_text("candidate-bytes", encoding="utf-8")
            prebuild_session = FakeVivadoEdifSession(
                {str(before): "(edif top (cell U0))"}
            )
            cache = OfficialLogicalFingerprintCache()
            cache.store(
                identity=fingerprint_checkpoint(before),
                fingerprint=build_logical_fingerprint(
                    vivado_session=prebuild_session,
                    checkpoint_path=before,
                    artifact_dir=root / "equivalence",
                    label="generation_0000_current_best_before",
                ),
            )
            session = FakeVivadoEdifSession(
                {
                    str(before): "(edif top (cell U0))",
                    str(after): "(edif top (cell SHOULD_NOT_EXPORT_BY_PATH))",
                },
                current_edif=" ( edif top\n(cell U0)) ",
            )

            result = compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0009",
                iteration=9,
                action_id="physopt.runtime",
                official_fingerprint_cache=cache,
                after_checkpoint_is_current_design=True,
            )

            self.assertTrue(result.ok)
            self.assertEqual(session.calls, [])
            self.assertEqual(len(session.current_calls), 1)
            payload = json.loads(Path(result.artifact_path or "").read_text(encoding="utf-8"))
            self.assertEqual(Path(payload["after"]["checkpoint_path"]), after)

    def test_current_design_after_export_fails_closed_without_prebuilt_before_cache(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            before.write_text("official-bytes", encoding="utf-8")
            after.write_text("candidate-bytes", encoding="utf-8")
            session = CurrentClobberingVivadoEdifSession(
                {
                    str(before): "(edif top (cell ORIGINAL))",
                    str(after): "(edif top (cell CANDIDATE))",
                },
                current_edif="(edif top (cell CANDIDATE))",
            )

            result = compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0010",
                iteration=10,
                action_id="physopt.runtime",
                after_checkpoint_is_current_design=True,
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.LOGICAL_FINGERPRINT_FAILED,
            )
            self.assertEqual(session.calls, [])
            self.assertEqual(session.current_calls, [])

    def test_current_design_after_export_fails_closed_on_stale_before_cache(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            before.write_text("official-v1", encoding="utf-8")
            after.write_text("candidate-bytes", encoding="utf-8")
            cache = OfficialLogicalFingerprintCache()
            prebuild_session = FakeVivadoEdifSession(
                {str(before): "(edif top (cell ORIGINAL))"}
            )
            cache.store(
                identity=fingerprint_checkpoint(before),
                fingerprint=build_logical_fingerprint(
                    vivado_session=prebuild_session,
                    checkpoint_path=before,
                    artifact_dir=root / "equivalence",
                    label="generation_0000_current_best_before",
                ),
            )
            before.write_text("official-v2", encoding="utf-8")
            session = CurrentClobberingVivadoEdifSession(
                {
                    str(before): "(edif top (cell UPDATED))",
                    str(after): "(edif top (cell CANDIDATE))",
                },
                current_edif="(edif top (cell CANDIDATE))",
            )

            result = compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0011",
                iteration=11,
                action_id="physopt.runtime",
                official_fingerprint_cache=cache,
                after_checkpoint_is_current_design=True,
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.LOGICAL_FINGERPRINT_FAILED,
            )
            self.assertEqual(session.calls, [])
            self.assertEqual(session.current_calls, [])

    def test_official_logical_fingerprint_cache_reuses_unchanged_official(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after_one = root / "scratch_1.dcp"
            after_two = root / "scratch_2.dcp"
            before.write_text("official-bytes", encoding="utf-8")
            after_one.write_text("scratch-one", encoding="utf-8")
            after_two.write_text("scratch-two", encoding="utf-8")
            session = FakeVivadoEdifSession(
                {
                    str(before): "(edif top (cell U0))",
                    str(after_one): "(edif top (cell U0))",
                    str(after_two): "(edif top (cell U0))",
                }
            )
            cache = OfficialLogicalFingerprintCache()

            first = compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after_one,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0001",
                iteration=1,
                action_id="test.validation_action",
                official_fingerprint_cache=cache,
            )
            second = compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after_two,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0002",
                iteration=2,
                action_id="test.validation_action",
                official_fingerprint_cache=cache,
            )

            self.assertTrue(first.ok)
            self.assertTrue(second.ok)
            exported = [call[0] for call in session.calls]
            self.assertEqual(exported.count(before), 1)
            self.assertEqual(exported.count(after_one), 1)
            self.assertEqual(exported.count(after_two), 1)

    def test_official_cache_stale_identity_forces_new_export(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after_one = root / "scratch_1.dcp"
            after_two = root / "scratch_2.dcp"
            before.write_text("official-v1", encoding="utf-8")
            after_one.write_text("scratch-one", encoding="utf-8")
            after_two.write_text("scratch-two", encoding="utf-8")
            session = FakeVivadoEdifSession(
                {
                    str(before): "(edif top (cell U0))",
                    str(after_one): "(edif top (cell U0))",
                    str(after_two): "(edif top (cell U0))",
                }
            )
            cache = OfficialLogicalFingerprintCache()

            compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after_one,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0001",
                iteration=1,
                action_id="test.validation_action",
                official_fingerprint_cache=cache,
            )
            before.write_text("official-v2-changed", encoding="utf-8")
            compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after_two,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0002",
                iteration=2,
                action_id="test.validation_action",
                official_fingerprint_cache=cache,
            )

            exported = [call[0] for call in session.calls]
            self.assertEqual(exported.count(before), 2)
            self.assertEqual(exported.count(after_one), 1)
            self.assertEqual(exported.count(after_two), 1)

    def test_missing_cached_official_evidence_rebuilds_instead_of_silently_passing(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after_one = root / "scratch_1.dcp"
            after_two = root / "scratch_2.dcp"
            before.write_text("official-bytes", encoding="utf-8")
            after_one.write_text("scratch-one", encoding="utf-8")
            after_two.write_text("scratch-two", encoding="utf-8")
            session = FakeVivadoEdifSession(
                {
                    str(before): "(edif top (cell U0))",
                    str(after_one): "(edif top (cell U0))",
                    str(after_two): "(edif top (cell U0))",
                }
            )
            cache = OfficialLogicalFingerprintCache()

            compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after_one,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0001",
                iteration=1,
                action_id="test.validation_action",
                official_fingerprint_cache=cache,
            )
            self.assertIsNotNone(cache.fingerprint)
            Path(cache.fingerprint.canonical_edif_path).unlink()

            result = compare_exact_logical_hash(
                vivado_session=session,
                before_checkpoint=before,
                after_checkpoint=after_two,
                artifact_dir=root / "equivalence",
                candidate_id="candidate-0002",
                iteration=2,
                action_id="test.validation_action",
                official_fingerprint_cache=cache,
            )

            self.assertTrue(result.ok)
            exported = [call[0] for call in session.calls]
            self.assertEqual(exported.count(before), 2)
            self.assertTrue(Path(cache.fingerprint.canonical_edif_path).exists())

    def test_exact_logical_hash_fails_closed_without_required_inputs(self) -> None:
        with repo_temp_dir() as tmp:
            result = evaluate_equivalence(
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                artifact_dir=Path(tmp),
                candidate_id="candidate-0003",
                iteration=3,
                action_id="test.validation_action",
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.LOGICAL_FINGERPRINT_FAILED,
            )
            self.assertTrue(Path(result.artifact_path or "").exists())

    def test_stale_edif_artifacts_are_not_reused_when_exporter_fails(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            raw = root / "candidate_before.logical.edn"
            canonical = root / "candidate_before.logical.canonical.edn"
            raw.write_text("(edif stale)", encoding="utf-8")
            canonical.write_text("(edif stale)", encoding="utf-8")

            with self.assertRaises(LogicalFingerprintError):
                build_logical_fingerprint(
                    vivado_session=FailingVivadoEdifSession(),
                    checkpoint_path=root / "official_output.dcp",
                    artifact_dir=root,
                    label="candidate_before",
                )

            self.assertFalse(raw.exists())
            self.assertFalse(canonical.exists())

    def test_before_export_failure_also_removes_stale_after_artifacts(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            evidence = root / "equivalence"
            evidence.mkdir()
            candidate_id = "candidate-0007"
            before_raw = evidence / "0007_candidate-0007_before.logical.edn"
            before_canonical = (
                evidence / "0007_candidate-0007_before.logical.canonical.edn"
            )
            after_raw = evidence / "0007_candidate-0007_after.logical.edn"
            after_canonical = (
                evidence / "0007_candidate-0007_after.logical.canonical.edn"
            )
            for path in (before_raw, before_canonical, after_raw, after_canonical):
                path.write_text("(edif stale)", encoding="utf-8")

            result = compare_exact_logical_hash(
                vivado_session=FailingVivadoEdifSession(),
                before_checkpoint=root / "official_output.dcp",
                after_checkpoint=root / "scratch_7.dcp",
                artifact_dir=evidence,
                candidate_id=candidate_id,
                iteration=7,
                action_id="test.validation_action",
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.LOGICAL_FINGERPRINT_FAILED,
            )
            for path in (before_raw, before_canonical, after_raw, after_canonical):
                self.assertFalse(path.exists(), str(path))

    def test_stale_edif_artifacts_are_not_reused_when_exporter_writes_nothing(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            raw = root / "candidate_after.logical.edn"
            canonical = root / "candidate_after.logical.canonical.edn"
            raw.write_text("(edif stale)", encoding="utf-8")
            canonical.write_text("(edif stale)", encoding="utf-8")

            with self.assertRaises(LogicalFingerprintError):
                build_logical_fingerprint(
                    vivado_session=SilentVivadoEdifSession(),
                    checkpoint_path=root / "scratch_1.dcp",
                    artifact_dir=root,
                    label="candidate_after",
                )

            self.assertFalse(raw.exists())
            self.assertFalse(canonical.exists())

    def test_recipe_certificate_mode_fails_closed_when_missing(self) -> None:
        with repo_temp_dir() as tmp:
            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=Path(tmp),
                candidate_id="candidate-0004",
                iteration=4,
                action_id="replicate.clustered.small",
            )

            self.assertFalse(result.ok)
            self.assertEqual(result.outcome, EquivalenceOutcome.FAIL)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.MISSING_CERTIFICATE,
            )
            self.assertEqual(result.certificate_validation_status, "missing")

    def test_recipe_certificate_mode_fails_closed_when_malformed(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            certificate = root / "bad_certificate.json"
            certificate.write_text("{not json", encoding="utf-8")

            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=root,
                certificate_path=certificate,
                candidate_id="candidate-0005",
                iteration=5,
                action_id="replicate.clustered.small",
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.MALFORMED_CERTIFICATE,
            )
            self.assertEqual(result.certificate_validation_status, "malformed")

    def test_recipe_certificate_mode_fails_closed_when_action_is_unsupported(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            certificate = root / "certificate.json"
            certificate.write_text("{}", encoding="utf-8")

            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=root,
                certificate_path=certificate,
                candidate_id="candidate-0006",
                iteration=6,
                action_id="move.detour_guided",
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.UNSUPPORTED_CERTIFICATE_MODE,
            )
            self.assertEqual(result.certificate_validation_status, "unsupported_certificate_mode")

    def test_replication_recipe_certificate_passes(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before, after = write_checkpoint_pair(root)
            payload = replication_certificate(before, after)
            certificate = root / "replication_certificate.json"
            certificate.write_text(json.dumps(payload), encoding="utf-8")

            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=root,
                certificate_path=certificate,
                candidate_id=payload["candidate_id"],
                iteration=payload["iteration"],
                action_id=payload["action_id"],
                before_checkpoint=before,
                after_checkpoint=after,
            )

            self.assertTrue(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.RECIPE_CERTIFICATE_MATCH,
            )
            self.assertEqual(
                result.certificate_validation_status,
                "clustered_replication_valid",
            )
            artifact = json.loads(result.artifact_path.read_text(encoding="utf-8"))
            self.assertEqual(artifact["method"], "replication_certificate_clustered_v1")

    def test_replication_recipe_certificate_rejects_invalid_proof(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before, after = write_checkpoint_pair(root)
            payload = replication_certificate(before, after)
            payload["preserved_boundary_pins"] = []
            payload["certificate_digest"] = replication_certificate_digest(payload)
            certificate = root / "replication_certificate.json"
            certificate.write_text(json.dumps(payload), encoding="utf-8")

            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=root,
                certificate_path=certificate,
                candidate_id=payload["candidate_id"],
                iteration=payload["iteration"],
                action_id=payload["action_id"],
                before_checkpoint=before,
                after_checkpoint=after,
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID,
            )
            self.assertEqual(
                result.certificate_validation_status,
                "clustered_replication_invalid",
            )

    def test_physopt_recipe_certificate_passes(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            before.write_text("input", encoding="utf-8")
            after.write_text("optimized", encoding="utf-8")
            scope_data = {
                "preset_ref": "physopt.runtime",
                "physopt_mode": "scoped_routing_opt",
                "physopt_directive": "routing_opt",
                "path_group_source": "generated_candidate",
                "path_group_names": ["pg_1234567890"],
                "target_candidate_group_ids": ["pg_1234567890"],
                "vivado_path_groups": [],
                "options": ["-routing_opt", "-path_groups", "pg_1234567890"],
                "physopt_command": (
                    "phys_opt_design -routing_opt -path_groups {pg_1234567890}"
                ),
                "timeout_sec": 180,
                "source_checkpoint_identity": fingerprint_checkpoint(before).to_dict(),
                "selected_group_validation": [],
                "group_path_commands": [
                    "set pg_1234567890_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
                    "set pg_1234567890_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
                    "group_path -name pg_1234567890 \\\n"
                    "  -from ${pg_1234567890_FROM} \\\n"
                    "  -to   ${pg_1234567890_TO}",
                ],
                "cleanup_group_path_commands": [
                    "group_path -default \\\n"
                    "  -from ${pg_1234567890_FROM} \\\n"
                    "  -to   ${pg_1234567890_TO}",
                ],
                "reports": {
                    "report_dir": "reports",
                    "global_timing_before": "reports/timing_summary_before.rpt",
                    "global_timing_after": "reports/timing_summary_after.rpt",
                    "report_phys_opt": "reports/phys_opt.rpt",
                    "local_timing": {
                        "pg_1234567890": {
                            "before": "reports/pg_1234567890_before.rpt",
                            "after": "reports/pg_1234567890_after.rpt",
                        }
                    },
                },
                "local_timing": [
                    {
                        "candidate_group_id": "pg_1234567890",
                        "worst_slack_before_ns": -0.2,
                        "worst_slack_after_ns": -0.1,
                        "path_count_before": 1,
                        "path_count_after": 1,
                        "report_file_before": "reports/pg_1234567890_before.rpt",
                        "report_file_after": "reports/pg_1234567890_after.rpt",
                    }
                ],
                "global_timing": {
                    "before": {
                        "setup_wns_ns": -0.2,
                        "setup_tns_ns": -2.0,
                        "report_file": "reports/timing_summary_before.rpt",
                    },
                    "after": {
                        "setup_wns_ns": -0.1,
                        "setup_tns_ns": -1.0,
                        "report_file": "reports/timing_summary_after.rpt",
                    }
                },
                "cleanup_succeeded": True,
                "evidence_used": [],
                "expected_risks": [],
                "post_run_checks": [],
            }
            certificate = _write_certificate(
                root,
                candidate_id="0001_physopt-runtime",
                iteration=1,
                action_id="physopt.runtime",
                recipe_name="physopt_portfolio",
                scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
                scope_data=scope_data,
                scratch_checkpoint=after,
            )

            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=root,
                certificate_path=certificate,
                candidate_id="0001_physopt-runtime",
                iteration=1,
                action_id="physopt.runtime",
                before_checkpoint=before,
                after_checkpoint=after,
            )

            self.assertTrue(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.RECIPE_CERTIFICATE_MATCH,
            )
            self.assertEqual(result.certificate_validation_status, "physical_only_recipe_valid")

    def test_physopt_recipe_certificate_accepts_generated_candidate_scope(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            before.write_text("input", encoding="utf-8")
            after.write_text("optimized", encoding="utf-8")
            scope_data = {
                "preset_ref": "physopt.runtime",
                "physopt_mode": "scoped_routing_opt",
                "physopt_directive": "routing_opt",
                "path_group_source": "generated_candidate",
                "path_group_names": ["PG_AUTO_0"],
                "target_candidate_group_ids": ["PG_AUTO_0"],
                "vivado_path_groups": [],
                "options": ["-routing_opt", "-path_groups", "PG_AUTO_0"],
                "physopt_command": (
                    "phys_opt_design -routing_opt -path_groups {PG_AUTO_0}"
                ),
                "timeout_sec": 180,
                "source_checkpoint_identity": fingerprint_checkpoint(before).to_dict(),
                "selected_group_validation": [
                    {
                        "candidate_group_id": "PG_AUTO_0",
                        "generated_vivado_path_group_name": "PG_AUTO_0",
                        "group_kind": "critical_path_branch_cluster",
                        "no_through_fallback": False,
                        "covered_seed_count": 2,
                        "group_width": 2,
                        "emit_through": {"object_kind": "net", "object_name": "n0"},
                        "path_group_tcl_resolution_status": "ok",
                    }
                ],
                "generated_group_kinds": ["critical_path_branch_cluster"],
                "no_through_fallback_flags": [False],
                "covered_seed_counts": [2],
                "group_widths": [2],
                "emit_through_summaries": [
                    {"object_kind": "net", "object_name": "n0"}
                ],
                "path_group_tcl_resolution_statuses": ["ok"],
                "group_path_commands": [
                    "set PG_AUTO_0_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
                    "set PG_AUTO_0_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
                    "set PG_AUTO_0_THROUGH [get_nets -quiet [list {top/net0}]]\n"
                    "group_path -name {PG_AUTO_0} \\\n"
                    "  -from    ${PG_AUTO_0_FROM} \\\n"
                    "  -through ${PG_AUTO_0_THROUGH} \\\n"
                    "  -to      ${PG_AUTO_0_TO}",
                ],
                "cleanup_group_path_commands": [
                    "group_path -default \\\n"
                    "  -from ${PG_AUTO_0_FROM} \\\n"
                    "  -through ${PG_AUTO_0_THROUGH} \\\n"
                    "  -to   ${PG_AUTO_0_TO}",
                ],
                "reports": {
                    "report_dir": "reports",
                    "global_timing_before": "reports/timing_summary_before.rpt",
                    "global_timing_after": "reports/timing_summary_after.rpt",
                    "report_phys_opt": "reports/phys_opt.rpt",
                    "local_timing": {
                        "PG_AUTO_0": {
                            "before": "reports/PG_AUTO_0_before.rpt",
                            "after": "reports/PG_AUTO_0_after.rpt",
                        }
                    },
                },
                "local_timing": [
                    {
                        "candidate_group_id": "PG_AUTO_0",
                        "worst_slack_before_ns": -0.2,
                        "worst_slack_after_ns": -0.1,
                        "path_count_before": 1,
                        "path_count_after": 1,
                        "report_file_before": "reports/PG_AUTO_0_before.rpt",
                        "report_file_after": "reports/PG_AUTO_0_after.rpt",
                    }
                ],
                "global_timing": {
                    "before": {
                        "setup_wns_ns": -0.2,
                        "setup_tns_ns": -2.0,
                        "report_file": "reports/timing_summary_before.rpt",
                    },
                    "after": {
                        "setup_wns_ns": -0.1,
                        "setup_tns_ns": -1.0,
                        "report_file": "reports/timing_summary_after.rpt",
                    },
                },
                "cleanup_succeeded": True,
                "evidence_used": [],
                "expected_risks": [],
                "post_run_checks": [],
            }
            certificate = _write_certificate(
                root,
                candidate_id="0001_physopt-runtime",
                iteration=1,
                action_id="physopt.runtime",
                recipe_name="physopt_portfolio",
                scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
                scope_data=scope_data,
                scratch_checkpoint=after,
            )

            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=root,
                certificate_path=certificate,
                candidate_id="0001_physopt-runtime",
                iteration=1,
                action_id="physopt.runtime",
                before_checkpoint=before,
                after_checkpoint=after,
            )

            self.assertTrue(result.ok)
            self.assertEqual(result.certificate_validation_status, "physical_only_recipe_valid")

    def test_reroute_recipe_certificate_rejects_pin_repair(self) -> None:
        with repo_temp_dir() as tmp:
            root = Path(tmp)
            before = root / "official_output.dcp"
            after = root / "scratch_1.dcp"
            before.write_text("input", encoding="utf-8")
            after.write_text("rerouted", encoding="utf-8")
            scope_data = _reroute_certificate_scope_data(before)
            scope_data["vivado_repair"]["pin_names"] = ["top/sink_a/D"]
            certificate = _write_certificate(
                root,
                candidate_id="0001_reroute-hot_branch",
                iteration=1,
                action_id="reroute.hot_branch",
                recipe_name="selective_reroute",
                scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
                scope_data=scope_data,
                scratch_checkpoint=after,
            )

            result = evaluate_equivalence(
                mode=EquivalenceMode.RECIPE_CERTIFICATE,
                artifact_dir=root,
                certificate_path=certificate,
                candidate_id="0001_reroute-hot_branch",
                iteration=1,
                action_id="reroute.hot_branch",
                before_checkpoint=before,
                after_checkpoint=after,
            )

            self.assertFalse(result.ok)
            self.assertEqual(
                result.failure_reason_code,
                EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID,
            )
            self.assertEqual(result.certificate_validation_status, "physical_only_recipe_invalid")


def _write_certificate(
    root: Path,
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    recipe_name: str,
    scope_kind: RecipeScopeKind,
    scope_data: dict[str, object],
    scratch_checkpoint: Path,
) -> Path:
    certificate = root / f"{candidate_id}.recipe_provenance.json"
    payload = {
        "schema_version": 1,
        "candidate_id": candidate_id,
        "iteration": iteration,
        "action_id": action_id,
        "preset_ref": action_id,
        "equivalence_mode": "RECIPE_CERTIFICATE",
        "action_params": {},
        "scratch_checkpoint_path": str(scratch_checkpoint),
        "mutation_status": "MUTATED_SCRATCH",
        "recipe_name": recipe_name,
        "recipe_version": "test",
        "scope_kind": scope_kind.value,
        "scope_data": scope_data,
        "scope_digest": stable_scope_digest(
            scope_kind=scope_kind,
            scope_data=scope_data,
        ),
        "failure_reason_code": None,
    }
    certificate.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return certificate


def _top_edif_with_interface(interface_ports: str, contents: str) -> str:
    return (
        "(edif top (library work (cell top (view netlist "
        f"(interface {interface_ports}) "
        f"(contents {contents})"
        "))))"
    )


def _reroute_certificate_scope_data(before_checkpoint: Path) -> dict[str, object]:
    branch_evidence = {
        "path_index": 1,
        "branch_index": 0,
        "net_name": "top/net_a",
        "source_pin": "top/src_a/Q",
        "sink_pin": "top/sink_a/D",
        "path_slack_ns": -0.2,
        "path_datapath_delay_ns": 4.2,
        "path_net_delay_ns": 2.7,
        "path_logic_delay_ns": 1.5,
        "path_group": "clk_fpl26contest",
        "route_signature": "top/net_a|top/src_a/Q|top/sink_a/D",
    }
    source_identity = fingerprint_checkpoint(before_checkpoint).to_dict()
    return {
        "recipe": "selective_reroute",
        "recipe_version": "test",
        "action_id": "reroute.hot_branch",
        "preset_ref": "reroute.hot_branch",
        "damage_mode": "branch_subtree",
        "repair_mode": "auto",
        "timeout_sec": 240,
        "max_branches": 1,
        "max_subpaths": None,
        "source_path_indexes": [1],
        "branch_indexes": {"1": [0]},
        "selected_branch_evidence": [branch_evidence],
        "route_signatures": [branch_evidence["route_signature"]],
        "timing_evidence_net_names": ["top/net_a"],
        "timing_evidence_sink_pins": ["top/sink_a/D"],
        "source_checkpoint_identity": source_identity,
        "reason_tags": ["branch_pin_scope"],
        "rw_localization": {
            "status": "ok",
            "candidate_dcp_path": "scratch_1.dcp",
            "resolved_scope": {"net_names": ["top/net_a"]},
            "disturbed_route": {"pip_count": 3},
            "repair_scope": {
                "mode": "targeted_nets_delay",
                "net_names": ["top/net_a"],
                "pin_names": [],
            },
            "selected_branch_evidence": [branch_evidence],
            "source_checkpoint_identity": source_identity,
            "candidate_checkpoint_identity": {},
        },
        "vivado_repair": {
            "command_family": "route_design",
            "repair_mode": "targeted_nets_delay",
            "net_names": ["top/net_a"],
            "pin_names": [],
            "options": ["-nets", "-delay"],
            "route_clean_validation": "immediate_report_route_status",
        },
    }


if __name__ == "__main__":
    unittest.main()

