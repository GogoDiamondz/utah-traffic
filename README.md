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

Current processed results are demonstration results based on free-flow travel times and modeled gateways. The original OSM cache may have reused data across Overpass endpoints. The network builder now isolates cache entries by endpoint, but the network and closure analysis must be rebuilt to refresh these outputs. Do not treat current scores as validated findings until that rebuild is complete. AADT validation and sensitivity analyses are also outstanding.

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

Demand aggregation, road-network construction, closure analysis, and the Streamlit map viewer are implemented. Validation against UDOT AADT and the sensitivity analysis in the design guide remain outstanding. Current processed results need a fresh endpoint-isolated rebuild before interpretation.
