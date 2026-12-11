# Utah County Road Closure Demo

This project estimates how a single modeled road-segment closure could affect Utah County commute times. Install the pinned packages with `python -m pip install -r requirements.txt`, then run the pipeline from the project root:

```powershell
python src/02_build_network.py
python src/03_build_demand.py
python src/04_build_criticality.py
streamlit run app.py
```

The network step downloads and caches the modeled OpenStreetMap roads under an endpoint-specific subdirectory of `cache/`. Public Overpass availability can delay or interrupt this step; rerunning it reuses successful cached responses from that same endpoint.

The interactive viewer uses OpenStreetMap's standard raster tiles at `https://tile.openstreetmap.org/` and displays the required attribution. The tile service is best-effort with no uptime guarantee; use it for normal interactive viewing only, follow its [tile usage policy](https://operations.osmfoundation.org/policies/tiles/), and do not bulk-download tiles.

The road network and processed road geometries are derived from OpenStreetMap. © OpenStreetMap contributors; data are available under the [Open Database License (ODbL)](https://www.openstreetmap.org/copyright).

## Results caveat

Current processed results are demonstration results based on free-flow travel times and modeled gateways. The original OSM cache may have reused data across Overpass endpoints. The network builder now isolates cache entries by endpoint, but the network and closure analysis must be rebuilt to refresh these outputs. A clean rebuild was attempted on 2026-12-04; the configured Overpass endpoint returned repeated HTTP 502 capacity errors and reported its request queue was full. The rebuild was stopped, and the existing network and processed outputs were not refreshed. Wait for the endpoint to recover or identify a suitable, permitted, reproducible source before retrying. Do not treat current closure scores as validated findings.

## Provisional AADT comparison

Run `python src/05_validate_aadt.py` to compare UDOT's 2023 AADT counts with modeled baseline worker volumes using the saved AADT workbook, route-measure snapshot, county boundary, and processed road outputs. Results are written to `data/processed/aadt_validation.csv` and `data/processed/aadt_validation_summary.json`; the summary records source hashes and method details.

The current comparison produced 701 route sections intersecting the county. Spearman rank correlations were 0.639 (694 matched sections) at 15 m, 0.617 (696) at 30 m, and 0.601 (697) at 50 m. These are provisional screening results, not independent validation of closure criticality: AADT measures vehicles/day while the model measures workers, route and road-network dates differ, and spatial matching depends on tolerance. The route snapshot had measure-coverage gaps for 35 AADT rows whose route IDs matched; not all necessarily intersect the county. An earlier exploratory pass reported 717 candidate sections, which this reproducible stage does not reproduce; the earlier inclusion criteria were not retained, so use the generated summary for the current counts. A clean OSM rebuild and sensitivity to other assumptions remain outstanding.

The validator also aggregates `added_person_minutes` and `stranded_workers` along each matched AADT section using the same overlap-length-weighted spatial method. In the saved snapshot, overlap-weighted added-person-minute ranks correlate with AADT at 0.529 at 15 m, 0.502 at 30 m, and 0.476 at 50 m (694, 696, and 697 matched sections). Stranded-worker ranks correlate weakly or negatively at -0.094, -0.077, and -0.067. These are descriptive rank comparisons, not validation of closure causality or of the current mixed-provenance network.

Validation plots for baseline volume and criticality metrics are written under `data/processed/aadt_validation/`. A deterministic `data/processed/aadt_validation_spot_check.csv` lists 20 sections with the largest 30 m AADT-versus-baseline rank gaps for manual review, including the route description from the saved UDOT route-measure snapshot for comparison with each AADT section description. It is a candidate hand-review list, not evidence that such review has occurred.

Run `python src/13_build_aadt_review_workbook.py` to create `data/processed/aadt_candidate_review_updated.xlsx`. Its candidate sheet places AADT, UDOT route-snapshot, and nearby OSM road descriptions side by side, with a map link and review fields; a second sheet lists the matched OSM segments. The workbook contains an AI-assisted first-pass map review dated 2026-12-09, with provisional statuses and notes; it is not student verification or external validation. The clean OSM refresh attempts on 2026-12-04 and 2026-12-07 were blocked by Overpass capacity errors. Map links open current OpenStreetMap for orientation and may not match the saved network snapshot. Copy the workbook before regenerating it if you want to preserve review notes.

## Speed sensitivity

Run `python src/06_sensitivity_analysis.py` to recompute all segment closures with assumed speeds for secondary, tertiary, and link roads set 20% lower and 20% higher than the configured values. Network topology, demand, gateways, and other settings are held fixed. The script compares added-person-minute and stranded-worker rankings with the current `edge_criticality.csv`, then writes per-scenario CSVs and a hash-bearing summary to `data/processed/speed_sensitivity/`. Use `--limit 20` only as a smoke test; limited previews are not full sensitivity results.

On the current 4,278-segment network, added-person-minute ranks correlated 0.971 with the reference when the selected speeds were 20% lower and 0.969 when 20% higher; 19/20 and 17/20 of the reference top 20 remained in the top 20 (23/25 and 24/25 for top 25), respectively. Stranded-worker rankings had correlation 1.000 and all 25 top-ranked segments remained in both scenarios. This indicates stability to these specific speed changes, not that the assumed speeds or closure estimates are accurate.

These are assumption stress tests, not empirically calibrated speeds or validation of traffic conditions. The analysis uses the saved network and demand artifacts in `data/interim/`; the network provenance caveat above applies, and the required intermediate inputs are not included in the repository.

## Gateway-assignment sensitivity

Run `python src/07_gateway_sensitivity.py` to compare current nearest-centroid assignment across 17 gateway groups with assignment to the nearest individual boundary-crossing representative, mapped back to the same 17 groups. This isolates the representative-point choice; it does not change the gateway grouping radius or network topology. Use `--limit 20` only as a smoke test.

On the current demand table, 8,579 of 83,455 OD rows (25,602 of 400,969 workers) changed gateway assignment. Despite that, added-person-minute ranks correlated 0.9999 with the reference and all 20 top-ranked segments remained in the top 20; stranded-worker rankings were unchanged. The provisional results are in `data/processed/gateway_sensitivity/summary.json` and `nearest_crossing.csv`. This supports ranking stability to this specific assignment-point change, not the accuracy of gateway assignment or the model's impacts.

Like the speed analysis, this uses local intermediate inputs in `data/interim/`, which are not included in the repository. The network provenance caveat above still applies.

## Gateway grouping-radius sensitivity

Run `python src/08_gateway_grouping_sensitivity.py` to recluster the same 24 saved boundary crossings at 1 km and 4 km, compared with the configured 2 km radius. This rebuilds virtual gateway nodes and connectors for each scenario, then recomputes all segment closures. It does not download or refresh roads. Use `--limit 20` only as a smoke test.

The 1 km scenario produced 18 groups, changed 8,782 OD rows (about 10%) and 21,690 workers (about 5%), and retained all 20 top added-person-minute segments; rank correlation was 0.995. The 4 km scenario produced 15 groups, changed 65,015 OD rows (about 78%) and 207,872 workers (about 52%); rank correlation was 0.988, with 16 of the reference top 20 retained (19/25 for top 25). These stress-test radii are not calibrated recommendations. Results are in `data/processed/gateway_grouping_sensitivity/summary.json` and the per-radius CSVs.

The analysis reuses the saved network and demand intermediates, so its outputs remain provisional and depend on local files not included in the repository.

## Tie-break sensitivity

Run `python src/09_tie_sensitivity.py` to recompute all closures with deterministic segment-ID perturbations of 0.001 and 0.1 seconds, compared with the configured 0.01 seconds. The perturbation is added to `routing_weight` for route selection only. Reported added-person-minute differences sum unperturbed `travel_time` attributes along the selected baseline and closure routes. Use `--limit 20` only as a smoke test.

Added-person-minute ranks correlated 1.000 with the reference at both 0.001 and 0.1 seconds; all 20 top-ranked segments remained in both scenarios. Stranded-worker rankings were unchanged. These results suggest ranking stability to the tested tie-break magnitudes, not certainty in near-equal route choices or model accuracy. Results are in `data/processed/tie_sensitivity/summary.json` and the per-scenario CSVs.

This analysis also uses the saved network and demand intermediates and inherits their provenance limitations.

Routing uses `routing_weight` to choose paths, but the reported delay now sums raw `travel_time` values along those selected paths. Closure deltas are bounded below by zero, matching the design guide's "closure never shortens a commute" sanity condition. This separates the tie-break perturbation from the reported time metric.

## Routing sanity checks

The routing tests cover the design guide's synthetic sanity cases: an unused disconnected dead-end scores zero; closing one of two parallel segments only 0.5 seconds slower adds about 0.83 person-minutes for 100 workers and strands nobody; closure scores do not report negative added person-minutes; and running the closure sweep leaves baseline graph weights and route distances unchanged.

For the saved network snapshot, OSM `ref` tags identify I-15 segments at ranks 6, 9-22, and 24 among the top 25 by added person-minutes (13 of the top 20). The highest-ranked segment is US 6. This is a snapshot-specific sanity check, not external validation; the results still require a fresh endpoint-isolated rebuild before interpretation.

## Processed outputs

The pipeline creates these app inputs in `data/processed/`:

- `edge_criticality.csv`: one row per modeled segment, with `seg_id`, `name`, `highway`, `baseline_volume`, `added_person_minutes`, `stranded_workers`, `avg_delay_min`, and `near_boundary`.
- `edge_geometry.geojson`: a GeoJSON FeatureCollection of the same segments. Every feature has a unique `properties.seg_id` matching exactly one CSV row.

The CSV contains saved closure-sweep results; do not make placeholder rows to satisfy the app. The geometry is generated alongside the network and can exist before the closure sweep finishes. Intermediate inputs, network snapshots, zone snapping diagnostics, and resumable closure checkpoints are stored under `data/interim/`; downloaded LODES files remain unchanged under `data/raw/`.

## Input caveat

The intended OD input is `JT00`, which counts all jobs. The supplied `JT03` file is private primary jobs, not an earnings bracket. `JT00` is downloaded to `data/raw/ut_od_main_JT00_2023.csv.gz`.

The demand builder checks row accounting and excludes through traffic and intra-tract trips. It removes exact duplicate OD pairs, and stops if duplicate pairs conflict. The supplied `JT03` file has 1,198,278 rows and no duplicate workplace/residence block pairs. The builder writes tract OD flows with demand-weighted centers. Because only OD data are supplied, centers are weighted by trips observed in the selected file and are not full residence/workplace weighted centers.

## Disclaimer

This analysis models Utah County's road network down to tertiary roads. Residential and other local streets are excluded. Outside-county commuters are assigned to the nearest modeled county gateway by straight-line distance; trips with both ends outside the county are dropped. Gateway concentration can overstate edge-road criticality, nearest-gateway assignment is approximate, and excluding local streets can make areas appear cut off. Results are most reliable for the major road system. Free-flow travel time does not model congestion.

## Status

Demand aggregation, road-network construction, closure analysis, the Streamlit map viewer, the provisional UDOT AADT comparison, and speed, gateway-assignment, gateway-grouping, and tie-break sensitivity analyses are implemented. The map now reports AADT/sensitivity evidence status without presenting it as external validation. Remaining work includes a fresh endpoint-isolated rebuild and any additional assumptions the student chooses to test. Current processed closure results need that rebuild before interpretation.

## Reproducibility manifest

Generate or refresh the hash-bearing package manifest with:

```powershell
python src/10_build_manifest.py
python src/10_build_manifest.py --check
```

The manifest is written to `data/processed/reproducibility_manifest.json`. It records the git commit, branch, dirty state, Python version, pinned and installed packages, and SHA-256 hashes for available source and generated artifacts. The technical stable-identifier registry is in `docs/artifact_registry.md`.

Use the repository entry point for the final local reproducibility check or the demonstration app:

```powershell
python run_project.py check
python run_project.py app
```

In the app, enter a full or partial road name in the sidebar and press **Search** or **Enter** to apply it. Search is submitted rather than applied on every keystroke so the map is not rebuilt while you type. Full names for the active road-class filters are listed below the multiselect.

To keep the map responsive, it shows at most the 200 highest-ranked matching segments for the selected map metric; the ranked table retains every matching row. A road-name search includes all matches when there are 200 or fewer, making it easier to find a particular road on the map. Selecting any table row shows that segment's full details even when it is outside the mapped subset.

Click a road segment on the map or select its row in the ranked table to show its details and baseline volume. A loading spinner appears while the map and segment details update. The table uses concise column labels; select a row to see its complete values and segment ID, or use the table's fullscreen control on a narrow screen. The CSV download retains the segment ID. Baseline volume is the modeled number of workers whose baseline route uses that segment on a typical weekday; it is not AADT or vehicles per day.

To make one controlled attempt to refresh the OSM road snapshot, stage and validate it before
promotion:

```powershell
python run_project.py refresh-osm
```

The refresh script uses one Overpass attempt, preserves live backups under the staged refresh
directory, rebuilds demand and criticality in staging, reruns AADT validation, and promotes
validated artifacts only after all required stages complete. Promotion prepares all replacement
files before updating live paths and rolls back already-replaced files if a later replacement
fails. This rollback protects against ordinary promotion errors but is not a filesystem-wide atomic
switch; a rollback error is reported and recovery backups are retained.

## Bounded AI and revision evidence

The repository records the technical AI authorization boundary, observable git/test trace, evaluation
cases, red-team findings, and stop conditions in `docs/bounded_ai_package.md`. The revision and
feedback plan is in `docs/feedback_revision_plan.md`. Machine-readable evidence is generated with:

```powershell
python src/11_build_ai_evidence.py
python src/11_build_ai_evidence.py --check
```

These artifacts document agent assistance and safeguards; they do not convert agent work into
student verification or final portfolio defense.
