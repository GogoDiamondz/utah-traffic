# Utah County Road Criticality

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

## Speed sensitivity

Run `python src/06_sensitivity_analysis.py` to recompute all segment closures with assumed speeds for secondary, tertiary, and link roads set 20% lower and 20% higher than the configured values. Network topology, demand, gateways, and other settings are held fixed. The script compares added-person-minute and stranded-worker rankings with the current `edge_criticality.csv`, then writes per-scenario CSVs and a hash-bearing summary to `data/processed/speed_sensitivity/`. Use `--limit 20` only as a smoke test; limited previews are not full sensitivity results.

On the current 4,278-segment network, added-person-minute ranks correlated 0.971 with the reference when the selected speeds were 20% lower and 0.969 when 20% higher; 23 and 24 of the reference top 25 remained in the top 25, respectively. Stranded-worker rankings had correlation 1.000 and all 25 top-ranked segments remained in both scenarios. This indicates stability to these specific speed changes, not that the assumed speeds or closure estimates are accurate.

These are assumption stress tests, not empirically calibrated speeds or validation of traffic conditions. The analysis uses the saved network and demand artifacts in `data/interim/`; the network provenance caveat above applies, and the required intermediate inputs are not included in the repository.

## Gateway-assignment sensitivity

Run `python src/07_gateway_sensitivity.py` to compare current nearest-centroid assignment across 17 gateway groups with assignment to the nearest individual boundary-crossing representative, mapped back to the same 17 groups. This isolates the representative-point choice; it does not change the gateway grouping radius or network topology. Use `--limit 20` only as a smoke test.

On the current demand table, 8,579 of 83,455 OD rows (25,602 of 400,969 workers) changed gateway assignment. Despite that, added-person-minute ranks correlated 0.9999 with the reference and all 25 top-ranked segments remained in the top 25; stranded-worker rankings were unchanged. The provisional results are in `data/processed/gateway_sensitivity/summary.json` and `nearest_crossing.csv`. This supports ranking stability to this specific assignment-point change, not the accuracy of gateway assignment or the model's impacts.

Like the speed analysis, this uses local intermediate inputs in `data/interim/`, which are not included in the repository. The network provenance caveat above still applies.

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

Demand aggregation, road-network construction, closure analysis, the Streamlit map viewer, a provisional UDOT AADT comparison, and speed and gateway-assignment sensitivity analyses are implemented. Sensitivity to other assumptions remains outstanding. Current processed closure results need a fresh endpoint-isolated rebuild before interpretation.
