from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from fpl26_agent.features.vivado_hold_risk import (
    GroupHoldRiskError,
    GroupHoldRiskPredicate,
    build_group_hold_risk_tcl,
    query_group_hold_risk,
)


def test_hold_risk_tcl_uses_structured_hold_query_without_path_group_state() -> None:
    predicate = _predicate()

    tcl = build_group_hold_risk_tcl(predicate)

    assert "get_timing_paths -hold" in tcl
    assert "-from $fpl26_hold_from_objs" in tcl
    assert "-through $fpl26_hold_through_objs" in tcl
    assert "-to $fpl26_hold_to_objs" in tcl
    assert "-max_paths 1 -nworst 1 -sort_by slack -no_report_unconstrained" in tcl
    assert "get_nets -quiet $fpl26_hold_through_names" in tcl
    assert "get_pins -quiet $fpl26_hold_from_names" in tcl
    assert "get_pins -quiet $fpl26_hold_to_names" in tcl
    assert "-group PG_AUTO_0" not in tcl
    assert "group_path" not in tcl
    assert "group_path_command" not in tcl


def test_hold_risk_tcl_omits_through_for_fallback_group() -> None:
    predicate = _predicate(emit_through=None, no_through_fallback=True)

    tcl = build_group_hold_risk_tcl(predicate)

    assert "-through" not in tcl
    assert "get_timing_paths -hold" in tcl


def test_hold_risk_predicate_rejects_malformed_inputs() -> None:
    with pytest.raises(GroupHoldRiskError, match="group_width"):
        _predicate(group_width=2)
    with pytest.raises(GroupHoldRiskError, match="clustered groups require emit_through"):
        _predicate(emit_through=None, no_through_fallback=False)
    with pytest.raises(GroupHoldRiskError, match="fallback groups must not"):
        _predicate(no_through_fallback=True)
    with pytest.raises(GroupHoldRiskError, match="unsupported emit_through"):
        _predicate(emit_through={"object_kind": "clock", "object_name": "clk"})
    with pytest.raises(GroupHoldRiskError, match="from_set must not contain duplicates"):
        _predicate(from_set=("top/src_reg/C", "top/src_reg/C"))


def test_query_group_hold_risk_parses_ok_record() -> None:
    session = FakeVivadoSession(
        "FPL26_GROUP_HOLD_RISK schema_version=1 status=ok "
        "query_mode=finalized_generated_group_predicate "
        "candidate_group_id=PG_AUTO_0 hold_slack_min_ns=0.083000"
    )

    result = query_group_hold_risk(session, _predicate(), queried_at_iteration=7)

    assert result.hold_slack_min_ns == 0.083
    assert result.queried_at_iteration == 7
    assert result.query_mode == "finalized_generated_group_predicate"
    assert result.candidate_group_id == "PG_AUTO_0"
    assert result.predicate_digest == _predicate().predicate_digest()
    assert session.calls[0]["operation"] == "group_hold_risk"


def test_query_group_hold_risk_fails_on_no_path_or_malformed_output() -> None:
    with pytest.raises(GroupHoldRiskError, match="No hold timing path"):
        query_group_hold_risk(
            FakeVivadoSession(
                "FPL26_GROUP_HOLD_RISK schema_version=1 status=no_hold_path "
                "candidate_group_id=PG_AUTO_0"
            ),
            _predicate(),
            queried_at_iteration=0,
        )
    with pytest.raises(GroupHoldRiskError, match="Expected one"):
        query_group_hold_risk(
            FakeVivadoSession(""),
            _predicate(),
            queried_at_iteration=0,
        )
    with pytest.raises(GroupHoldRiskError, match="Missing hold-risk field"):
        query_group_hold_risk(
            FakeVivadoSession(
                "FPL26_GROUP_HOLD_RISK schema_version=1 status=ok "
                "candidate_group_id=PG_AUTO_0"
            ),
            _predicate(),
            queried_at_iteration=0,
        )


def _predicate(**overrides: Any) -> GroupHoldRiskPredicate:
    values = {
        "candidate_group_id": "PG_AUTO_0",
        "generated_vivado_path_group_name": "PG_AUTO_0",
        "target_clock": "clk_fpl26contest",
        "from_set": ("top/src_reg/C",),
        "to_set": ("top/dst_reg/D",),
        "emit_through": {"object_kind": "net", "object_name": "top/net0"},
        "no_through_fallback": False,
        "group_width": 1,
    }
    values.update(overrides)
    return GroupHoldRiskPredicate(**values)


class FakeVivadoSession:
    def __init__(self, stdout: str) -> None:
        self.stdout = stdout
        self.calls: list[dict[str, Any]] = []

    def run_tcl(self, script: str, *, operation: str) -> Any:
        self.calls.append({"script": script, "operation": operation})
        return SimpleNamespace(stdout=self.stdout)
