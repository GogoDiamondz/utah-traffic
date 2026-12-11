# Utah County Road Closure Demo UI Design

## Purpose

Design a demonstration interface for exploring the road-criticality results described in the project design guide. The primary experience is an interactive map: users can see where modeled closures add the most commute time, select a segment, and inspect its effects alongside a ranked list.

This is a presentation layer over saved analysis outputs. It must not calculate or imply results that the pipeline has not produced. The repository now implements the major-road network, demand mapping, closure analysis, sensitivity summaries, and a provisional AADT screening stage. If generated outputs are missing or inconsistent, show a clear unavailable-data state rather than sample scores or fabricated map features. The current saved network remains subject to the documented mixed-endpoint provenance caveat.

## Audience and demo story

The interface is for a class-project presentation and for people who want to understand the model without reading its output tables directly.

Suggested walkthrough:

1. Start with the county map and explain that color represents added person-minutes from a single-segment closure.
2. Select a high-scoring segment to see affected commute demand, added time, and stranded workers.
3. Compare it with another segment using the ranked list and filters.
4. Review the model assumptions and boundary caveat before drawing conclusions.

## Recommended implementation direction

Build a small Python web app that reads the saved criticality table and road geometry; do not make the browser rerun the analysis. A practical stack for this Python project is Streamlit for the page and controls, a Leaflet-based map component for line rendering and click selection, and a linked table/chart for comparison. Add these UI packages only when implementation begins, then pin them in `requirements.txt`.

The map needs selectable road segments and a click event that updates the detail panel and table selection. Confirm the chosen map component supports those interactions before committing to it. If that is not practical, use a generated interactive HTML map as a fallback, with segment tooltips and popups; note that linked filtering and selection may be more limited.

## Page structure

Desktop layout:

```text
┌─────────────────────────────────────────────────────────────────────┐
│ Utah County Road Closure Demo                About model  Data status │
│ Which modeled road segments matter most if closed?                    │
├─────────────────────────────────────────────────────────────────────┤
│ [Added person-minutes] [Stranded workers] [Affected workers] [Top road]│
├───────────────────────┬───────────────────────────────┬─────────────┤
│ Explore                │ Interactive map               │ Segment     │
│ Metric                 │                               │ details     │
│ Road class             │ Utah County road network       │ Name / class│
│ Boundary roads         │                               │ Score       │
│ Search                 │                               │ Workers     │
│                       │                               │ Delay       │
├───────────────────────┴───────────────────────────────┴─────────────┤
│ Ranked segments: sortable table                                      │
├─────────────────────────────────────────────────────────────────────┤
│ Method, assumptions, and required study-boundary disclaimer           │
└─────────────────────────────────────────────────────────────────────┘
```

On narrow screens, stack the controls, map, selected-segment details, and table vertically. Reflow summary metrics into wider rows rather than clipping labels or values, and allow explanatory text to wrap. Keep the disclaimer and model notes accessible below the map.

## Main components and behavior

### Plain-language wording

Use **workers using this road** in place of "baseline volume" in user-facing labels. Reserve "baseline" for formal model or rubric discussion so readers do not confuse a model's starting route with the course rubric's baseline. Define a person-minute as one person delayed by one minute, describe stranded workers as workers the model cannot reroute, and explain that a gateway is a map point where modeled trips enter or leave the county. Prefer "road type" and "near the county edge" to unexplained technical fields. Keep internal column names unchanged in the data contract.

### Header and status

- Title: **Utah County Road Closure Demo**
- Subtitle: **Explore how a single road-segment closure may affect modeled weekday commutes.**
- Show a compact status such as **Results loaded** or **Analysis outputs not available**.
- Include a visible link or expandable section for **How to read this map** and **Model assumptions**.

### Summary cards

When valid analysis results are loaded, show:

- Highest displayed `added_person_minutes` segment, with its road name if available.
- Total `stranded_workers` across the displayed or selected scope; label the scope explicitly.
- Number of workers whose usual modeled route uses the selected segment (`baseline_volume`).
- Number of segments in the current filtered view.

Do not show a county-wide total as a sum of per-segment scores: the same commuter may use multiple segments, so such a sum is not a unique-commuter count. If the denominator or aggregation scope is unclear, omit the card rather than infer one.

### Controls

- **Color roads by:** `Added commute time` (default), `Unable to reroute`, or `Workers using this road`.
- **Road class:** multi-select using available `highway` values.
- Show the complete active road-class names outside the compact multi-select chips so truncated chips do not hide filter state.
- **Boundary roads:** include/exclude segments where `near_boundary` is true. Keep them included by default but visually flagged, consistent with the guide's intent to show them separately rather than headline them.
- **Search:** match road `name`; provide a clear empty state if no road names match.
- **Reset filters:** restore the default metric and full available result set.

Filters apply consistently to the map and ranked table. They must not silently change the underlying score or imply that rerunning the model has occurred.

### Interactive map

- Center the initial view on Utah County and fit the modeled road geometry to the viewport.
- Render modeled segments as selectable lines over a subdued basemap. Do not render ordinary local streets as if they were part of the modeled analysis.
- To keep the interface responsive, cap the mapped features at the 200 highest-ranked matching segments for the active map metric while retaining all matching rows in the ranked table. Searching a road name should map every match when the result set is within the cap; explain when a selected table row is outside the mapped subset.
- Color lines with a sequential scale for the active metric; include a labeled legend with units. Treat zero as a valid result, not missing data.
- Make high-impact segments easy to find with the map's ranked-feature cap, while keeping lower-ranked results available in the table. Use a robust, documented scale (for example, quantile breaks) and show the actual selected segment value in the detail panel.
- Mark `near_boundary` segments with a distinct outline or pattern and explain the marker in the legend. Keep the edge-effect zone visible in the map key.
- Hover/focus tooltip: road name (or “Unnamed segment”), road class, active metric and value, segment ID, plus a boundary flag when applicable.
- Click/tap a segment to select it, highlight it, and update the detail panel and ranked table selection.
- Show a loading spinner while the map and selected-segment details are being rebuilt after filters or selection changes.
- Provide standard zoom and pan controls, a reset-to-county-extent control, and a visible scale where supported.
- Keep basemap attribution visible.

If geometry or map data are unavailable, replace the map with an explicit message naming the missing input. Never draw guessed roads or substitute a different geographic boundary without labeling it.

### Selected-segment details

Show fields that are present in the analysis output:

- Road `name` and `highway` class; use **Unnamed segment** when no name is available.
- `added_person_minutes` — total added commute time across affected, reachable workers, per weekday, one way.
- `stranded_workers` — workers whose modeled trip has no remaining path after closure.
- `baseline_volume` — modeled workers whose usual route uses this segment on a typical weekday; this is not a vehicle or traffic count.
- `avg_delay_min` — average added minutes per affected, reachable worker.
- `near_boundary` — a visible edge-effect warning when true.

Explain that stranded workers are counted separately and are not assigned an artificial delay penalty. If a value is null or absent, show **Not available** rather than zero.

### Ranked segment table

Default sort: `added_person_minutes`, descending. Use concise columns for rank, road name, road type, extra time, cannot reroute, usual-route workers, and near-edge flag. Support sorting and selecting a row to synchronize the map and detail panel. Allow download of the currently displayed rows as CSV if the app framework supports it.

Boundary-flagged rows should be clearly labeled and easy to distinguish; do not silently exclude them from the analysis results.

Use concise table labels and widths that keep common values readable. Make the full segment ID and values available in selected-segment details; do not rely on ellipses or hover-only text for critical information. Keep the table's fullscreen option available on narrow screens.

## Data contract for implementation

The primary table is the planned `data/processed/edge_criticality.csv` from `config.yaml`. Expected fields from the design guide:

| Field | UI use |
| --- | --- |
| `seg_id` | Stable row and feature identity; required for map/table selection |
| `name` | Display name and search |
| `highway` | Road-class filter and display |
| `baseline_volume` | Baseline-use metric |
| `added_person_minutes` | Default score and map color |
| `stranded_workers` | Stranded-worker metric |
| `avg_delay_min` | Selected-segment detail |
| `near_boundary` | Edge-effect flag |

The table alone is not enough to draw the road network. The implementation also needs segment geometry keyed by the same `seg_id` (for example, a GeoJSON or GeoDataFrame produced by the network/report stage). Confirm and document that geometry output before building the map. Validate that IDs join uniquely, geometries are valid, required numeric fields are numeric, and missing values are not mistaken for zero.

The UI should display the analysis metadata available from `config.yaml`, including LODES year/part and relevant speed assumptions, and should not present the `JT03` subset as an all-jobs result. The README identifies `JT00` as the intended input and notes that the current demand build is not a complete analysis.

## Required model notes and disclaimer

Include a concise **What this does / does not mean** section near the map:

- Scores represent modeled, one-way weekday commute effects for a single segment closure.
- Travel times are free-flow estimates; they do not model congestion, signals, or capacity.
- Results reflect modeled work trips and the modeled major-road network, not every trip or local street.
- A high score indicates limited modeled alternatives under these assumptions; it is not a real-time safety or closure prediction.

Include the following study-boundary disclaimer on the page, accessible without opening a download or navigating away:

> **Study boundary and its limits.** This analysis models Utah County's road network down to tertiary roads (motorways, trunk, primary, secondary and tertiary roads, plus ramps and links). Residential and other local streets are excluded. Points where major roads cross the county line are treated as *gateway nodes*. Commuters who live or work outside the county are assigned to the gateway nearest their home or job tract's center, measured in a straight line, and trips with both ends outside the county are dropped as through traffic. As a result:
>
> - Roads near gateways may look more critical than they are, because all outside traffic is forced through one point. Results near the county edge should not be over-interpreted.
> - Nearest-gateway assignment is an approximation and may not match the route a real commuter would use.
> - Because local streets are excluded, some areas may appear cut off by a closure when a back street would in fact provide access. Results are most reliable for the major road system.

## States and error handling

- **No results yet:** state that the analysis outputs have not been generated and identify the expected result and geometry files. Do not show empty-looking KPIs as zero.
- **Loading:** show a short progress indicator while reading files; avoid blocking the whole page longer than needed.
- **No matching filters:** preserve controls and offer **Reset filters**.
- **No selected segment:** show instructions to select a map line or table row.
- **Invalid or mismatched data:** show a clear error with the missing/invalid field or geometry join; do not silently drop all features or show success-shaped fallback content.
- **Partial optional fields:** render the available information and mark absent values as unavailable.

## Accessibility and visual direction

- Use a restrained, high-contrast palette with one sequential score scale and a separate boundary-warning treatment. Do not rely on color alone; pair boundary status with a label/pattern.
- Ensure table rows and controls are keyboard-operable. Provide an accessible table equivalent to map selection, visible focus states, and text alternatives for selected feature details.
- Use labels with units (person-minutes, workers, minutes) and avoid unexplained abbreviations.
- Keep map labels and controls legible at presentation scale; do not put essential caveats only in hover tooltips.

## Acceptance criteria for the demonstration

1. With valid table and geometry outputs, the map shows only modeled segments and each selectable feature joins to exactly one `seg_id`.
2. Selecting a segment on the map or in the table updates the same detail panel and highlight.
3. The active metric, legend units, tooltip, and detail values stay in sync.
4. Filters update the map and table together and can be reset.
5. Boundary-flagged segments are identifiable and the required disclaimer is visible on the page.
6. Zero scores remain visible as valid results; missing values are labeled unavailable.
7. With current/incomplete project outputs, the app clearly communicates that results are unavailable and does not fabricate values or features.
