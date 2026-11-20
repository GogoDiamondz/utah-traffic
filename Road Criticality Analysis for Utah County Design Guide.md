# Road Criticality Analysis for Utah County: Design Guide

*Design guide for a class project · prepared November 20, 2026*

## 1. Purpose and question

**Question:** Which road segments in Utah County, if closed, would add the most commute time for the people who rely on them?

**Metric (decided):** a segment's criticality is the **total increase in commute time** across all commuters whose baseline route uses it, measured in person-minutes per weekday (one way). Commuters who become unable to reach their destination are counted separately as *stranded*, not given an arbitrary penalty.

**Deliverable:** a reproducible Python pipeline that outputs a criticality score for every road segment, a ranked table, and a map. An interactive click-a-segment view is optional and comes last.

## 2. Study boundary and limits (disclaimer)

> **Study boundary and its limits.** This analysis models Utah County's road network down to tertiary roads (motorways, trunk, primary, secondary and tertiary roads, plus ramps and links). Residential and other local streets are excluded. Points where major roads cross the county line are treated as *gateway nodes*. Commuters who live or work outside the county are assigned to the gateway nearest their home or job tract's center, measured in a straight line, and trips with both ends outside the county are dropped as through traffic. As a result:
>
> - Roads near gateways may look more critical than they are, because all outside traffic is forced through one point. Results near the county edge should not be over-interpreted.
> - Nearest-gateway assignment is an approximation and may not match the route a real commuter would use.
> - Because local streets are excluded, some areas may appear cut off by a closure when a back street would in fact provide access. Results are most reliable for the major road system.

This text must appear in the final report and in any map or app.

## 3. Definitions

| Term | Meaning |
| --- | --- |
| **Zone** | A census tract. The first 11 digits of a 15-digit census block code identify its tract; the first 5 identify its county. Utah County is state 49, county 049 (code 49049). |
| **Gateway** | A virtual node standing in for outside-the-county travel, placed where a modeled road crosses the county line. |
| **Segment** | One simplified road edge, with both travel directions closed together. |
| **Baseline** | Every commuter takes the fastest path through the unclosed network. |
| **Affected pair** | A home-zone to work-zone pair whose baseline path uses the closed segment. |

For a closed segment *s*, with *w* the number of commuters on a pair and *T* the travel time in minutes:

- **Added commute time:** sum over affected pairs that remain reachable of *w* × (T\_closed − T\_baseline)
- **Stranded commuters:** sum of *w* over affected pairs with no path after closure
- **Average delay per affected worker:** added commute time divided by the affected, reachable commuters

Segments used by no baseline path score zero by definition. Expect many zeros. That is a result, not a bug.

## 4. Data to retrieve

Everything is free and needs no account.

| # | Dataset | Where | Used for |
| --- | --- | --- | --- |
| 1 | LODES origin-destination file, Utah, main part, all jobs, 2023: `ut_od_main_JT00_2023.csv.gz` | Folder `https://lehd.ces.census.gov/data/lodes/LODES8/` (version 8.4 includes 2023) | Commute demand. Use the total-jobs column (`S000`) as the worker count. |
| 2 | Utah geography crosswalk: `ut_xwalk.csv.gz` | Same LODES8 folder | Block-to-tract mapping and block center coordinates. **Verify** the coordinate columns in the LODES technical document in that folder. |
| 3 | Road network | OpenStreetMap, pulled in code with the `osmnx` package | Network graph. Save a snapshot so results are reproducible. |
| 4 | Utah County boundary polygon | Simplest: osmnx place lookup for Utah County, Utah. **Verify** the polygon looks right. | Defines the study boundary |
| 5 | UDOT annual average daily traffic (AADT) | `https://connect.udot.utah.gov/business/traffic-data/traffic-statistics/` (AADT history for state and federal-aid roads) | Validation only |
| 6 | UGRC statewide roads (optional) | `https://gis.utah.gov/data/transportation/roads-system/` (shapefile and geodatabase downloads) | Cross-checking OSM where something looks wrong |

**Not needed in v1:** the LODES out-of-state (aux) file. Out-of-state residents working in Utah are a small share of demand, and the Utah crosswalk has no coordinates for out-of-state homes. List this as a limitation.

**Also not needed:** the workplace and residence total files (WAC, RAC). You can derive home-weighted and work-weighted tract centers from the OD file itself (see 6.4).

**Reproducibility:** record the LODES version and year, the OSM download date, and the AADT year in `config.yaml`.

## 5. Pipeline overview

| Stage | Script | Input | Output | Check before moving on |
| --- | --- | --- | --- | --- |
| 1 | `01_get_data.py` | URLs and config | `data/raw/*` | Files open; row counts logged |
| 2 | `02_build_network.py` | OSM, county polygon | `data/interim/network.graphml`, `gateways.parquet` | Map plot looks like Utah County; one connected component |
| 3 | `03_build_demand.py` | LODES, crosswalk | `data/interim/od_zones.parquet` | Totals reconcile with the raw file (see 6.4) |
| 4 | `04_snap_zones.py` | Demand, network | `zone_nodes.parquet` | Snap distances plotted; outliers flagged |
| 5 | `05_baseline_paths.py` | Network, zone nodes, demand | Baseline times, edge-to-pair index, edge volumes | Volumes on I-15 are the highest in the county |
| 6 | `06_closure_sweep.py` | Baseline outputs | `data/processed/edge_criticality.parquet` | Sanity cases pass (section 8) |
| 7 | `07_validate.py` | Edge volumes, AADT | Validation plots and numbers | Rank correlation reported |
| 8 | `08_map_report.py` | Criticality table | Maps, ranked table | Disclaimer present |

## 6. Design decisions

### 6.1 Network

- Fetch with osmnx using a custom highway filter: motorway, trunk, primary, secondary, tertiary, and their `_link` variants.
- Build the graph from the county polygon **buffered by a few kilometers**, and keep edges that cross the boundary, so outside endpoints of crossing roads are available as gateway candidates. In osmnx this is the `truncate_by_edge` option on polygon-based downloads. Verify the name in your installed version's documentation.
- Use osmnx's simplification so each stretch between intersections is one edge.
- Keep only the **largest strongly connected component** so no zone is stranded by a data quirk.

### 6.2 Travel time

Free-flow time only: edge length divided by speed. No congestion, no capacity, no signal delay in v1.

- Use the OSM `maxspeed` tag where present.
- Where it is missing, fill by road class. Starting defaults, all tunable: motorway 65 mph, trunk 55, primary 40, secondary 35, tertiary 30, links 25. Put these in `config.yaml` and note them in the report.
- osmnx has helper functions for adding speeds and travel times. Check the exact signatures in your installed version, and mind units (osmnx works in km/h).

**Implication:** the model finds where there is no good alternative, not where traffic is heavy. Say so in the report.

### 6.3 What a segment is

Simplified edges, closed in both directions. Give each segment an ID from its endpoints and key, ordered so both directions share one ID:

```python
seg_id = (min(u, v), max(u, v), key)
```

If a road is two separate one-way edges (a divided highway), treat each carriageway as its own segment unless you have a reason to merge them, and note this choice.

### 6.4 Demand

1. Load the OD file. Keep `w_geocode` (work block), `h_geocode` (home block), and `S000` (workers).
2. Derive home tract = first 11 characters of `h_geocode`; work tract likewise from `w_geocode`.
3. Keep rows where the home tract or the work tract is in Utah County (county code 49049). Drop rows where both ends are outside: that is through traffic.
4. Aggregate to tract-to-tract flows by summing `S000`.
5. **Reconciliation check:** the sum of workers you keep, plus the sum you drop, must equal the total in the filtered file. Log all three numbers.
6. Drop intra-tract pairs (home and work in the same tract). They have zero modeled travel time and can't be affected. Report how many workers this removes. It will be a notable share.

**Tract centers:** compute a home-weighted center for each tract (block coordinates weighted by workers living there) and a work-weighted center (weighted by jobs located there), both from the OD file and crosswalk. Home zones use the first, work zones the second.

### 6.5 Snapping zones to the network

- Project to a metric coordinate system, then snap each center to its nearest network node (osmnx has a nearest-node function).
- Log the snap distance for every zone and plot the distribution. Flag zones far from any modeled road (a threshold around 2 km is a reasonable start; tune after looking at the plot).
- Because residential roads are excluded, a snapped node may be a poor stand-in for where people actually enter the network. This is accepted and disclosed.

### 6.6 Gateways and out-of-county tracts

1. Candidate gateways: network nodes just outside the county that are connected to a node inside it.
2. Group candidates that are close together (start with about 2 km) into one gateway. Divided highways produce two crossing points per direction, and they should become one gateway. Implementation: add one virtual node and connect it to each member with zero-time edges in both directions. The directed road edges still enforce direction.
3. Each out-of-county tract (home or work end) is assigned to the **nearest gateway by straight-line distance**, measured from the tract's weighted center.
4. Flag every edge within roughly 5 km of the county line in the output (the edge-effect zone). Keep them in the results but mark them, and do not headline them.

### 6.7 Closure semantics

A closure removes both directions of one segment. Recompute fastest paths for affected pairs only. A pair with no remaining path counts as stranded.

Tie caution: when two routes take nearly equal time, the baseline path is arbitrary, which can make one segment look critical and its twin look irrelevant. Mitigate by adding a tiny deterministic perturbation to edge times (for example, a hash of the segment ID scaled to a fraction of a second) and by running a sensitivity check (section 8).

## 7. Compute plan

A brute-force sweep (close each segment, reroute everything) is wasteful. Use this:

1. **Baseline:** for each origin node, run one single-source shortest-path search and keep the predecessor tree. Reconstruct each pair's path and build an index: segment to the list of pairs using it. Also accumulate baseline edge volumes (the sum of workers per segment).
2. **Sweep:** for each segment with at least one affected pair, remove it, rerun the search only from origins that have affected pairs, and compute the added time and stranded workers for those pairs. Restore the segment and continue.
3. **Save** the table once. The map and any interactive view are then lookups.

**Library choice:** prototype with networkx on a small area (for example, the Provo-Orem core) to get the logic right. For the full county, switch to a faster library. igraph or scipy's sparse-graph routines are the usual choices. I have not benchmarked them on this network, so measure on the small area first.

**Parallelism:** segments are independent, so a process pool works, each worker holding its own copy of the graph.

**Scope limit:** single closures only. Multiple closures break the affected-pairs shortcut.

## 8. Validation

Expect moderate agreement, not a perfect match. The model ignores congestion, covers only work trips, and uses tract-level demand.

**A. Volume check.** Using baseline edge volumes from step 5, compare to UDOT AADT on state and federal-aid roads.

- Matching AADT sections to OSM edges is its own task (spatial join plus road name or route number). Budget time for it and spot-check by hand.
- Compare **ranks** (Spearman correlation), not raw values, because LODES commuters are not total traffic.

**B. Criticality vs. AADT.** Compare the criticality ranking to AADT. Report it, and explain gaps rather than tuning the model to close them.

**C. Sanity cases (must pass).**

- A dead-end road scores about zero.
- Closing a segment parallel to another with similar speed scores low.
- I-15 sections score among the highest in the county.
- Closing a segment never makes any commute shorter.
- Removing no segment reproduces the baseline exactly.

**D. Sensitivity.** Rerun with (i) default speeds changed by ±20%, (ii) gateway grouping radius of 1 km and 4 km, (iii) the tie-breaking perturbation changed. Report how much the top-20 list changes. Rankings that survive are your findings; rankings that don't should be reported as fragile.

## 9. Outputs

`edge_criticality.parquet` columns:

| Column | Meaning |
| --- | --- |
| `seg_id` | Segment ID |
| `name`, `highway` | Road name and class from OSM |
| `baseline_volume` | Workers whose baseline path uses it |
| `added_person_minutes` | Total added commute time (one way, per weekday) |
| `stranded_workers` | Workers with no alternative |
| `avg_delay_min` | Added time per affected, reachable worker |
| `near_boundary` | True if in the edge-effect zone |

The daily total is one way. If you want round trips, multiply by two and say so; keep that factor in `config.yaml`.

**Report items:** top 20 segments (boundary-flagged ones shown separately), a map colored by added time with stranded segments marked, the validation results, and the disclaimer.

## 10. Repository layout

```
utah-criticality/
  config.yaml          # versions, speed defaults, radii, thresholds
  data/raw/            # downloads, untouched
  data/interim/        # network, demand, zone nodes
  data/processed/      # criticality table, maps
  src/                 # numbered scripts above
  notebooks/           # exploration and figures
  tests/               # sanity-case tests
  docs/data_dictionary.md
  README.md
```

Pin package versions in `requirements.txt`. Cache every download. Make each stage re-runnable from its saved inputs.

## 11. Milestones

| # | Milestone | Done when |
| --- | --- | --- |
| 1 | Data downloaded and loadable | Files open; demand reconciliation numbers match |
| 2 | Network built | Plot looks right; largest component kept; gateways placed and plotted |
| 3 | Demand mapped | Zones snapped; snap distances reviewed |
| 4 | Baseline working on a small area | Edge volumes look plausible on a few known roads |
| 5 | Closure sweep on the small area | All sanity cases pass |
| 6 | Full county run | Table saved; runtime recorded |
| 7 | Validation and sensitivity | Numbers and plots produced |
| 8 | Map and report | Disclaimer included |
| 9 (optional) | Interactive viewer | Click a segment, see its stats |

## 12. Known limitations and items to verify

**Limitations to state in the report:**

- Free-flow times only: results reflect lack of alternatives, not congestion.
- Work trips only. Utah County's large student population is likely underrepresented, so campus-area roads may be understated (reasoned, not verified).
- LODES counts jobs, not people, has no time-of-day detail, and does not reflect remote work.
- Residents of Utah County who work outside Utah, and out-of-state residents working in Utah, are not in the main file and are excluded.
- Tract-level demand hides short trips. Intra-tract commuters are dropped.
- Typical weekday only. This is not a real-time or day-of tool.

**Verify before relying on them:**

- Exact column names in the LODES OD file and the crosswalk (see the technical document in the LODES8 folder).
- The osmnx function names and options in your installed version.
- That the county polygon from the place lookup matches the true boundary.
- That the 2023 Utah files are present in the LODES8 folder.
