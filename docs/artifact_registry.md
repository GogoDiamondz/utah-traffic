# Artifact Registry

This registry identifies the technical artifacts used for the Utah County road-criticality
demonstration. It is not the student-authored final portfolio.

| Artifact ID | Artifact | Type | Status | Owner | Uses / dependencies |
|---|---|---|---|---|---|
| CFG-001 | `config.yaml` | Configuration | Current | Student project | Settings for every pipeline stage |
| SRC-002 | `src/02_build_network.py` | Code | Implemented; rebuild blocked | AI-assisted implementation | `CFG-001`, Overpass/OSM sources |
| SRC-003 | `src/03_build_demand.py` | Code | Implemented | AI-assisted implementation | JT00 OD and crosswalk |
| SRC-004 | `src/04_build_criticality.py` | Code | Implemented | AI-assisted implementation | Network, demand, gateways |
| SRC-005 | `src/05_validate_aadt.py` | Code | Implemented; provisional | AI-assisted implementation | AADT workbook, route snapshot, boundary, geometry |
| SRC-006 | `src/06_sensitivity_analysis.py` | Code | Implemented; provisional | AI-assisted implementation | Saved graph, demand, reference criticality |
| SRC-007 | `src/07_gateway_sensitivity.py` | Code | Implemented; provisional | AI-assisted implementation | Saved graph, gateway groups, demand |
| SRC-008 | `src/08_gateway_grouping_sensitivity.py` | Code | Implemented; provisional | AI-assisted implementation | Saved boundary crossings and graph |
| SRC-009 | `src/09_tie_sensitivity.py` | Code | Implemented; provisional | AI-assisted implementation | Saved graph and stable segment IDs |
| SRC-010 | `src/10_build_manifest.py` | Code | Implemented | AI-assisted implementation | Repository files and installed package metadata |
| SRC-011 | `run_project.py` | Entry point | Implemented | AI-assisted implementation | Compile, tests, manifest check, Streamlit app |
| SRC-012 | `src/11_build_ai_evidence.py` | Code | Implemented | AI-assisted implementation | Bounded-AI evidence and git trace |
| SRC-013 | `src/13_build_aadt_review_workbook.py` | Code | Implemented | AI-assisted implementation | AADT candidates, UDOT route snapshot, OSM geometry, criticality |
| DAT-001 | `data/raw/ut_od_main_JT00_2023.csv.gz` | Source data | Present | LODES source | Intended all-jobs OD input |
| DAT-002 | `data/raw/ut_xwalk.csv.gz` | Source data | Present | Census crosswalk source | Tract/block mapping |
| DAT-003 | `data/raw/udot_aadt_history_2023.xlsx` | Source data | Present | UDOT | AADT validation |
| DAT-004 | `data/raw/udot_routes_alrs_county_bbox_2026-12-04.json` | Source snapshot | Present | UDOT ArcGIS service | M-value route geometries |
| DAT-005 | `data/raw/utah_county_boundary_osm_2026-11-20.geojson` | Source snapshot | Present | OpenStreetMap snapshot | County clipping |
| OUT-001 | `data/processed/edge_criticality.csv` | Generated output | Present; provisional | Pipeline | Closure-sweep model |
| OUT-002 | `data/processed/edge_geometry.geojson` | Generated output | Present; provenance caveat | Pipeline | Map geometry |
| OUT-003 | `data/processed/aadt_validation_summary.json` | Generated evidence | Present; provisional | Pipeline | AADT rank comparison |
| OUT-004 | `data/processed/aadt_validation_spot_check.csv` | Review candidate list | Present; unverified | Pipeline | 30 m baseline-versus-AADT rank gaps |
| OUT-006 | `data/processed/aadt_candidate_review_updated.xlsx` | Review workbook | Present; unverified | SRC-013 | Side-by-side AADT, UDOT route, and OSM labels; map links |
| OUT-005 | `data/processed/reproducibility_manifest.json` | Generated registry evidence | Present | SRC-010 | Hashes, versions, git state |
| UI-001 | `app.py` | Application | Implemented | AI-assisted implementation | OUT-001 and OUT-002 |

## Stability and status rules

- Stable identifiers in this table identify artifact roles, not immutable file content.
- Generated artifacts must record source hashes or generated manifests before they are relied on.
- Provisional means the result was computed and checked, but external validity or complete rebuild provenance remains uncertain.
- Missing hand verification must not be converted into student verification in summaries or reports.
- A clean git worktree is not evidence that generated outputs are externally validated.
