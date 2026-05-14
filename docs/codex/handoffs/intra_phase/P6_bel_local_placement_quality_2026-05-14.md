# P6 BEL-Local Placement Quality - 2026-05-14

## Summary

Added BEL-local placement quality to FF/LUT/short-cone target selection and candidate evidence. The placement search still keeps existing hard legality gates (`isUsableFor`, LUT pin-map/output availability, short-cone placement preconditions), but equal-geometry targets now rank by deterministic BEL-local evidence before falling back to lexicographic `placementKey()`.

The motivating `vtr_mcml_2025.1` artifact pair is now explainable:

- Earlier run `tools/phase6/outputs/20260514T133858741897Z/vtr_mcml_2025.1/replicate.clustered.medium/` selected `SLICE_X57Y81/AFF`, preserved cleanly, and promoted from `62.247121` to `62.402496 MHz`.
- Later runs such as `tools/phase6/outputs/20260514T164127227007Z/vtr_mcml_2025.1/replicate.clustered.medium/` selected `SLICE_X57Y81/AFF2`, preserved cleanly, and promoted from `62.247121` to `62.379140 MHz`.
- Both had the same old geometry placement target quality (`0.8964`), so the prior order fell through to BEL-name/key ordering. The new score records why AFF and AFF2 are not equivalent at the BEL/site-wire level.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Adds `belLocalPlacementQualityEvidence(...)`, `belLocalPlacementQualityScore(...)`, and candidate evidence helpers.
  - Evidence includes target site/BEL, occupied-site status, free-BEL proof, output BEL-pin/site-wire/site-pin mapping cost, FF control-pin cost, boundary input route cost status, and optional RW TimingModel output estimate.
  - Target sorting now compares distance, then BEL-local quality descending, then `placementKey()`.
  - Indexed FF/LUT placement targets carry the same score/evidence so region-index lookups use the same ordering.
  - FF secondary BEL variants such as `AFF2`/`AQ2` get a small deterministic local cost, without applying the suffix rule to LUT BEL names like `A6LUT`.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
  - `PlacementTarget` now stores BEL-local placement quality score/evidence and emits it in target maps.
  - `forSourceCell(...)` and `forConeCell(...)` preserve that evidence.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
  - Placement quality now blends existing geometry with BEL-local target quality.
  - Candidate score components emit `placement_quality_score`, `bel_local_placement_quality_score`, `placement_quality_model`, and `placement_quality_evidence`.
  - Timing-estimated candidates refresh placement evidence with `rw_timing_output_estimate_ps` when already available.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Candidate summaries now include placement quality score/model/evidence and the optional RW timing output estimate.

- `tests/unit/test_worker_feature_source.py`
  - Adds source-level coverage that BEL-local quality sorts before placement key, AFF scores higher than AFF2 under the FF secondary-variant evidence, FF/LUT/short-cone scorers consume the score, and candidate summaries expose the evidence.

## Verification

Requested unit slice:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q
```

Result: `154 passed, 33 subtests passed`.

Direct Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"
$build = 'java/rw_worker/build/classes/java/main'
New-Item -ItemType Directory -Force -Path $build | Out-Null
$sources = Get-ChildItem -Path 'java/rw_worker/src/main/java' -Recurse -Filter '*.java' | ForEach-Object { $_.FullName }
javac -cp $jar -d $build $sources
```

Result: passed outside sandbox. The first sandboxed compile hit the known RapidWright standalone jar `AccessDeniedException`; rerun with approval passed.

Focused source-only check also passed:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py -q
```

Result: `98 passed, 6 subtests passed`.

## Notes

- No Vivado roundtrip was added for placement scoring. The new evidence is from local RapidWright placement/site/BEL metadata plus optional TimingModel values that the planner already computed.
- Route, hold, pulse, equivalence, and certificate gates were not weakened.
- This seam does not hardwire `vtr_mcml_2025.1`; AFF/AFF2 is covered as a same-site FF BEL tie shape.
