# Utah County Road-Criticality Demonstration: Portfolio

## 1. Reproducible Project Package

### Consequential question

Which modeled Utah County road segments, if closed, would add the most delay to weekday worker commutes? The intended users of a future evidence-supported answer could include transportation analysts or agency staff, but no operational decision owner or authority was established. UDOT is a theoretical decision owner. It did not approve this project or establish that the model is suitable for real decisions.

### Package status

The repository provides a project entry point, installation instructions, generated data artifacts, tests, a reproducibility manifest, and the Streamlit demonstration application. The user can run `python run_project.py check` for compile, pytest, manifest, and AI-evidence checks. The most recent check compiled successfully and passed 32 tests and five subtests, but did not pass overall: the manifest check found changed hashes for `README.md` and `app.py` and an expected file, `docs/aadt_candidate_review_guide.md`, missing from the working tree. Because the check stops at the first failing step, the bounded-AI check did not run in that invocation. `python run_project.py app` launches the demo. `python run_project.py refresh-osm` is the controlled one-attempt staged refresh entry point.

The package uses pinned Python dependencies and records installed environment information in the reproducibility manifest. It does not contain secret credentials or intentionally sensitive data. Deterministic behavior is used where tie-break and routing outputs require it. Some intermediate network and demand artifacts are stored outside the committed package, while the repository records hashes and statuses for available evidence.

### Student contribution

I decided which datasets to use, what question the system should ask, and how users should interact with the app. I helped steer the interface and used AI to brainstorm database and data-source options, but I selected the project datasets. I personally reviewed project sources and datasets, the user interface, app behavior, and model logic. I found it initially surprising that many individual closures had low added person-minute estimates. I interpreted this in light of excluded local roads, omitted traffic behavior, signal waits, congestion, and the limited trip representation.

### Reproduction

From the project folder in PowerShell, run:

```powershell
python -m pip install -r requirements.txt
python run_project.py check
python run_project.py app
```

The first command installs the packages, the second runs the package checks, and the third starts the demonstration app in the browser. The app command can be run even when the manifest check is failing. Read `README.md` before interpreting current closure outputs.

The clean OSM rebuild remains blocked. The package should not be described as validating real-world road criticality until live inputs and closure behavior are reproduced and field evidence is considered.

## 2. Concise System Report

The project models a consequential question but does not itself authorize an answer or action. The central claim is limited: on a saved graph of Utah County major roads, closing one modeled segment may reroute modeled work trips and change estimated commute time under free-flow assumptions.

The project estimates closure effects for 4,278 saved road segments. Its usual-route worker count is the number of modeled workers whose no-closure route uses a segment on a typical weekday. Added person-minutes sum estimated delay across modeled trips, while stranded workers identify modeled workers for whom no usable route is found in the closed-network solution. These metrics are not direct observations of congestion or actual travel disruption.

I selected this demonstration framework because it turns an otherwise subjective criticality discussion into a reproducible what-if analysis. Alternatives include waiting for a reproducible network source, retaining the project at demo scope, adding field and traffic-signal observations, or testing broader multi-segment closure scenarios. A real-world recommendation would require a legitimate transportation decision owner and stronger evidence. UDOT is only a theoretical owner for this draft.

## 3. System Charter and Artifact Registry

### Charter

- **Purpose:** Demonstrate route-based sensitivity to hypothetical road-segment closures.
- **Represented world:** Utah County major roads, tract-to-tract work trips, and free-flow edge travel times.
- **Not represented:** congestion, signal operations, real-time incidents, every local street, all trip purposes, detailed driver behavior, or construction sequencing.
- **Primary affected parties:** everyday commuters and workers who could experience changes or whose information could support a transportation decision.
- **Current authority:** no authorized operational owner or decision.
- **Stop condition:** stop or mark results provisional when source provenance is uncertain, the network cannot be refreshed reproducibly, or outputs conflict with field evidence.

The artifact registry documents stable identifiers, status, owner, dependencies, uses, and locations. It includes source data, pipeline code, generated criticality and geometry outputs, sensitivity summaries, the UI, reproducibility evidence, and the bounded-AI package. Registry links are especially important for tracing a segment ID backward to source geometry and forward to the app and generated metrics.

## 4. Observation, Semantics, and Representation

### Observation boundary

The demand analysis uses 2023 LODES work-trip observations. It counts jobs in the intended `JT00` input; LODES counts jobs, not necessarily unique people. Intra-tract and through trips are excluded according to the project rules, and outside-county commuters are assigned to modeled gateways rather than exact observations. Home and work tract centers are weighted averages of block coordinates, using the `S000` job counts in OD flows remaining after through and intra-tract rows are removed. These are trip-flow-weighted proxy centers, not full residence-weighted or workplace-weighted centers from LODES RAC/WAC totals.

The road network uses OSM-derived major roads, including selected motorway, trunk, primary, secondary, tertiary, and link categories. Residential and other local roads are excluded. Gateway assignment is approximate, and its location can concentrate trips at edge-road segments.

### Provenance

The existing network snapshot has a mixed-endpoint cache caveat. A clean endpoint-isolated OSM rebuild was attempted on 2026-12-04 and again on 2026-12-07. Overpass reported capacity or queue-full 502 responses, and the staged refresh was not promoted. Live artifacts were preserved. This means the current road geometry and closure outputs should not be presented as a newly refreshed 2026 road network.

### Semantics and units

An edge represents a modeled road segment. The saved field `baseline_volume` means modeled workers whose usual no-closure route uses that segment. `added_person_minutes` means the estimated total commute-time increase for affected modeled workers. `stranded_workers` means modeled workers with no usable route after closure. `near_boundary` identifies possible gateway-related boundary effects.

AADT is a separate unit: vehicles per day. Modeled baseline volume counts workers on typical weekdays. AADT therefore cannot be compared directly as a magnitude with worker volume. It can only provide a tentative rank-level screening comparison.

### Representations

The primary representation is a weighted graph: nodes are intersections or gateway points, edges are road segments, and edge weights contain route-selection and elapsed-travel attributes. A second representation is tabular and geometric: segment IDs join the criticality CSV to GeoJSON features. The table supports exact values and filtering; the map provides spatial orientation but can be misleading if the live OSM tile labels are assumed to match the saved network exactly. A third materially useful representation is the ranked table, although it shares the same underlying data rather than constituting a different evidence source.

## 5. Evidence and Reasoning Package

### Exploratory and explanatory evidence

I reviewed sources and datasets, selected the analysis inputs, inspected app behavior, and studied the model logic. I did not personally perform the full candidate-by-candidate map review described in the AI-assisted AADT workbook. The repository's automated routing sanity cases cover a disconnected dead-end, parallel alternatives, nonnegative-delay behavior, no-op closure, rerouting, stranded workers, and bidirectional closure.

The latest package-check run passed compilation, 32 tests, and five subtests. The overall check then failed at the manifest step because its recorded hashes are stale for `README.md` and `app.py`, and it expects `docs/aadt_candidate_review_guide.md`, which is absent. The bounded-AI evidence check did not run after that failure. The routing tests show that the implementation behaves as specified in synthetic cases; they do not establish real-world accuracy.

### Verification

Verification asks whether the implementation follows its defined graph rules. Synthetic routing tests cover a disconnected dead-end, parallel alternatives, nonnegative delays, no-op closure behavior, rerouting, stranded workers, and closing both directions of a segment. The saved I-15 ranking is a snapshot sanity check. These checks do not compare predicted effects with observed outcomes.

### Evaluation and central model

Evaluation asks how well modeled results correspond to evidence outside those synthetic code tests. That evaluation is incomplete: the AADT comparison is provisional rank-level screening, and no held-out or comparable real closure dataset is available.

The reference case is the saved graph with no closure. The closure sweep removes or disables a segment, recalculates the affected routes, compares closure travel time with the no-closure travel time, and aggregates worker-time changes. The routing perturbation used for tie-breaking changes route-selection weights only; reported delay is calculated from unperturbed elapsed-travel attributes. This is a deterministic graph scenario, not a trained predictive model.

### AADT evidence

The UDOT 2023 AADT rank comparison uses 701 eligible county-intersecting route sections. At 15 m matching tolerance, the Spearman rank correlation was 0.639 across 694 matched sections. At 30 m it was 0.617 across 696 sections, and at 50 m it was 0.601 across 697 sections. Criticality-versus-AADT rank correlations were weaker and are not segment-level validation.

The AADT comparison is uncertain because units differ, source dates differ, route measures have coverage gaps, spatial matching depends on a tolerance, and the saved OSM provenance is incomplete. It is therefore a rank-level screening comparison.

### Sensitivity evidence

The repository's sensitivity evidence is generated on the saved network and demand artifacts. In the speed test, 19 of the reference top 20 segments remained top 20 when selected road speeds were lower and 17 of 20 remained top 20 when speeds were higher; rank correlations were 0.971 and 0.969. Gateway representative-point testing retained all top 20 segments and produced a rank correlation of 0.9999 for added person-minutes. Gateway grouping produced correlations of 0.995 at 1 km and 0.988 at 4 km, with the 4 km scenario retaining 16 of 20 top segments. Tie-break perturbations produced rank correlations of 1.000 in both tested cases.

These figures show stability under specific perturbations. They do not prove calibrated speeds, correct gateway assignment, accurate network geography, or real closure impacts.

### Causal question and failure limits

The causal question is not whether a statistic merely correlates with AADT, but whether removing a real road would change real worker travel behavior and time. The project does not estimate that causal effect. Free-flow assumptions omit congestion and signals. Gateway concentration can overstate edge-road criticality. Tract aggregation can conceal local heterogeneity. Omitted local streets can make diversion appear worse or better than it is. A clean OSM rebuild and real-world closure evidence are needed before stronger interpretation.

## 6. Simulation, Alternatives, and Decision

### Model purpose and represented world

The simulation purpose is demonstration and ranking of modeled closures, not real-time forecasting or operational authorization. The represented world includes major roads, work commutes, and route alternatives under a single-segment closure. Its objective is to identify segments associated with large modeled delay or worker stranding. Constraints include 2023 data, free-flow times, selected road classes, tract demand, gateway approximations, and available source snapshots.

### Alternatives

The meaningful alternatives are:

1. Keep the package as a demonstration and clearly label all closure scores provisional.
2. Wait for an endpoint-isolated, reproducible OSM rebuild and rerun the full closure and sensitivity package.
3. Obtain field evidence, comparable closure observations, traffic counts, signal behavior, and local-road diversion patterns.
4. Use a larger construction-scale or multi-segment closure model if the decision is about construction rather than a one-edge outage.

The first option is the most defensible current choice. It avoids an unsupported real-world recommendation. The second and third options could support stronger claims. The fourth option would test the scale that matters for construction, but it would not remove the need for validation.

### Tradeoffs

A clean rebuild could improve network fidelity but would replace existing outputs and may require a permitted source and substantial rerun work. Field evidence could improve validation but is expensive and may not isolate closure causality. Keeping the project demonstrative is easy and honest but limits policy usefulness. Adding larger closures may better match construction impacts while increasing uncertainty in substitution behavior and work-trip timing.

### Recommendation

I recommend that the project remain in demonstration mode until a clean reproducible network rebuild and real-world comparable evidence are available. UDOT could be a theoretical future decision owner, but no owner has authorized operational use. The most useful next evidence would include measured delay or travel-time changes from a real comparable closure, field traffic counts, route and local-road behavior, signal operations, congestion, and construction-scale scenarios.

## 7. Bounded AI Package

AI assistance was permitted to inspect code and data, implement technical changes, run tests, and document evidence. It was not permitted to invent stakeholder approval, replace unavailable source data, or represent agent work as human verification.

The AI's context included the repository instructions, README, design notes, source code, tests, and project status. Interface and skill versions were only partially observable, so they are not presented as fully verified.

I used AI to steer the UI design and to brainstorm data-source and database options. I selected the datasets and made the project decisions. I also reviewed sources, datasets, UI behavior, and model logic. AI performed generated analysis and an initial AADT map review, but I did not personally verify all 20 candidate road matches. Therefore the candidate statuses and notes are not human-verified evidence.

Verification evidence includes routing and AADT-matching tests, manifest checks, bounded-AI checks, and app-entry tests. Evaluation and robustness evidence are separate: the AADT comparison is provisional screening, and the sensitivity runs test rank stability under selected changes to saved inputs. Neither establishes real-world closure accuracy. Red-team review highlighted route-weight versus elapsed-time semantics, AADT unit mismatch, mixed OSM provenance, and the distinction between agent work and student verification.

The observable trace is the git history, test runs, manifest hashes, refresh status, and bounded-AI evidence artifact. An assistance log remains a separate student-authored record if required. Stop conditions include repeated public endpoint failure, uncertain provenance, failed checks, or claims that exceed the evidence.

## 8. Feedback, Responsibility, and Revision Plan

High or stranded-worker scores could attract attention even if underlying network and demand assumptions are weak. AADT agreement could be mistaken for validation. Boundary effects could overstate edge-road criticality.

Future monitoring should track source hashes, network provenance, joined segment IDs, test counts, rank stability, and data age. Monitoring should distinguish a route-map mismatch from an actual model limitation and preserve the 2023 source year.

Results should remain contestable through stable segment IDs, source rows, route sections, and map/table views. A real transportation decision should have a confirmed owner. Operational use should stop if sources change, route evidence conflicts with stronger field observations, or a rebuild introduces unresolved provenance.

Corrections should be made at the producer, followed by focused regression tests and the full package check. Old evidence should not be overwritten without a correction reason and supersession record. Version labels and generated dates should be retained.

The model package should be retired if the source contracts expire, 2023 is no longer relevant to the decision, OSM provenance cannot be reproduced, or the decision depends on congestion, signals, or local roads that the model does not represent.

# Individual Written Defense — Draft

## The question and the decision

My project asks which modeled road segments in Utah County would add the most delay to worker commutes if closed. The affected parties include everyday commuters and workers who might face rerouting or longer travel, and future transportation staff or agencies could use the information to ask better questions. However, I did not establish a transportation decision owner or obtain agency approval. UDOT could be a theoretical owner, but this model is not reliable enough for a real-life closure decision as it stands.

I chose the datasets and the question. I also designed the major points of app interaction and evaluated sources and datasets, the UI, app behavior, and model logic. AI helped with implementation and with brainstorming UI and database options, but I selected the datasets and remain responsible for the project decisions.

## What I observed and represented

The project combines 2023 LODES work-trip observations with an OSM-derived major-road graph and UDOT route/AADT evidence. The demand stage uses origin-destination job flows and tract-level centers. It removes intra-tract and through trips and assigns outside-county trips to gateways. The home and work centers are averages of block coordinates weighted by the `S000` job flows remaining after those exclusions, for home and work blocks respectively. They are proxies based on observed flows in this file, not full residence and workplace centers based on all resident workers or jobs. It is therefore not a complete representation of every Utah County trip.

The observation process matters because the model inherits choices made before closure analysis begins. LODES is useful for work-trip patterns, but it is not a complete travel-demand dataset. It does not observe every vehicle type, trip purpose, or exact worker route. The tract crosswalk and tract centers add another spatial approximation. A road that appears busy may attract many modeled trips while an omitted local street may serve trips that the model reroutes incorrectly or ignores entirely.

The 2023 source dates are visible limitations rather than minor metadata. Utah County roads, employment patterns, and traffic behavior may have changed since that year. The UDOT snapshot used for AADT route geometry was collected separately and may not share the same road definitions or network dates as OSM. The project should treat these sources as records that require translation, not identical observations of the same system.

Road identity is another important boundary. The live map can help orient a road, but OSM data in the app may differ from the saved network snapshot. A road segment is identified by a stable `seg_id`; this joins the graph geometry to a CSV row and the app. The geometry, ranked table, and map are three views of one saved result, not independent evidence sources.

The units are also consequential. `baseline_volume` counts modeled workers, while UDOT AADT counts vehicles per day. Added person-minutes are modeled commute-time totals, not measured lost time. AADT and worker counts can rank differently even when both correspond approximately to a busy road. This prevented me from presenting AADT agreement as validation.

## Model and causal question

The baseline is the saved graph with no closure. For each modeled segment, the closure sweep removes or disables that edge and recalculates routes. The project aggregates changes in route elapsed travel across modeled workers. It reports added person-minutes and stranded workers separately. Stranded workers do not receive an invented delay; they receive a separate count.

The model does not select a real alternate route from observed driver behavior. It calculates a shortest path from the modeled graph under selected weights and travel-time assumptions. Congestion, turning delays, signal queues, incidents, road conditions, and driver preferences may make real choices differ. The model also gives no separate prediction for a particular time of day.

This was initially surprising because many individual closures had low or zero apparent added person-minutes. The low values became understandable when I considered that the model omits actual driving behavior, signal waiting, congestion, most local streets, several trip purposes, and many substitution details. The model may understate or overstate an effect even if its graph computation is internally consistent.

The model is deterministic graph-based scenario analysis. It is not a trained predictive model, and it does not estimate the causal effect of an actual closure. The causal question is whether removing a real road would change real worker travel, behavior, diversion, and time. A rank calculated from modeled routes cannot answer that question alone.

## Verification and uncertainty

**Verification:** The implementation includes synthetic routing sanity checks. They cover a disconnected dead-end, a parallel route alternative, nonnegative delay, rerouting, stranded workers, no-op closure behavior, and bidirectional closures. The latest run compiled the project and passed 32 tests and five subtests. These tests show that the code follows its defined graph logic in specified cases; they do not measure real-world predictive performance.

The overall `python run_project.py check` did not pass: the manifest step reported changed hashes for `README.md` and `app.py`, and a missing expected file, `docs/aadt_candidate_review_guide.md`. Since the check stops at the first failing step, the bounded-AI check was not reached. This is a package-integrity failure after the tests, not a failing test suite.

**Evaluation:** External evaluation remains incomplete. The I-15 appearance among some of the highest saved closure ranks is a snapshot sanity check, not independent validation. A recognizable major road in the output does not establish correct edge matching or real criticality. The snapshot requires a fresh rebuild before I use it to support a claim about the current road system.

The I-15 appearance among some of the highest saved closure ranks is a snapshot sanity check, not independent validation. A recognizable major road in the output is useful to inspect, but it does not establish correct edge matching or real criticality. The snapshot requires a fresh rebuild before I use it to support a claim about the current road system.

Generated sensitivity results add evidence about stability under selected assumption changes. With selected minor-road speeds lowered or raised by 20 percent, Spearman rank correlations for added person-minutes were 0.971 and 0.969. The reference top 20 retained 19 of 20 segments in the lower-speed case and 17 of 20 in the higher-speed case. Gateway representative-point testing retained all 20 top segments with a rank correlation of 0.9999. Gateway grouping at 1 km retained all 20 and had a correlation of 0.995; at 4 km it retained 16 of 20 and had a correlation of 0.988. Tested tie-break perturbations produced rank correlations of 1.000. These are robustness checks, not external evaluation. They do not prove that the assumptions or the saved network are accurate.

These sensitivity tests hold much of the network and demand fixed while changing one or a few assumptions. They answer whether a ranking changes when a particular model choice changes. They do not answer whether the reference assumptions are correct. Repeating an analysis on a saved snapshot can improve implementation confidence without producing external validity.

## AADT screening and evidence limits

The AADT comparison produced rank correlations of 0.639 at 15 m, 0.617 at 30 m, and 0.601 at 50 m. It matched 694, 696, and 697 of 701 eligible route sections. This is a screening comparison, not a held-out validation of closure criticality. AADT is vehicles per day, modeled baseline volume is workers, and the spatial tolerance affects which saved OSM segments enter the match.

A 20-candidate review workbook exists for the largest rank gaps. I did not personally verify all 20 road matches. AI produced a first-pass map review, but live OSM labels may differ from the saved network snapshot. A candidate list can identify places requiring attention; it does not turn the model or the OSM match into verified truth.

## Failure limits and source freshness

The most important limitation is network provenance. The saved network may reflect responses from mixed Overpass endpoints. A staged refresh was attempted on 2026-12-04 and again on 2026-12-07, but public Overpass capacity or queue errors returned HTTP 502. The staged outputs were not promoted and the live artifacts were preserved. No new network snapshot was created.

The demand and AADT inputs are from 2023. They may not describe current travel patterns or 2026 road conditions. Gateway concentration, nearest-gateway assignment, excluded local streets, free-flow speeds, and tract-level aggregation can also change which segments appear important. The project has sensitivity evidence for some assumptions but no complete external validation.

## Alternatives and responsibility

The reasonable choices are to keep the project as a demonstration, rebuild and rerun the network from a reproducible permitted source, or gather real-world closure evidence. The most responsible current choice is the first one until stronger evidence is available. The second would improve the geometry and freshness, while the third would test whether modeled closure impacts correspond to observable disruption.

The strongest near-term evidence could begin with a small set of comparable, well-recorded closure or construction events. For each event, an analyst could compare the closed route, closure period, nearby diversion patterns, traffic counts, signal timing, and observed travel-time change. A match would still require careful interpretation because incidents differ, but it would test actual behavior rather than only two modeling products.

For real construction-scale decisions, the model should also test larger or multi-segment closures. The current one-segment framework may not match the geographic extent or diversion pattern of construction. Field evidence should include comparable closure travel times, traffic counts, route choice, congestion, signal behavior, and local-road use. A legitimate decision owner, such as UDOT in theory, would need to decide whether that evidence is sufficient.

A real recommendation would need to distinguish audience and action. The project can support questions about where to collect more evidence or where to inspect diversion risk. It should not tell an agency to close or preserve a road without confirmed ownership, safety review, congestion evidence, local-road capacity, and stakeholder consultation. My personal recommendation is therefore limited to further testing and field validation, not implementation.

## Revision and conclusion

My decision should be revised or escalated if the network source changes, a source record conflict appears, field observations differ materially from the model, or a clean rebuild is completed and changes the rank. Monitoring should track source hashes, segment IDs, join failures, test counts, ranking stability, and review status.

Corrections should be made at the producer, followed by a focused regression test and full package check. Results should retain supersession dates and prior evidence rather than silently replacing it. The package should be retired if 2023 is no longer relevant, source contracts expire, provenance cannot be reproduced, or an operational decision depends on congestion and signal behavior that the model does not represent.

Within those limits, the project is a useful reproducible scenario tool. It shows how work-trip demand, road topology, routing, and closure assumptions interact. It does not yet show that a particular Utah County road is actually critical, that a proposed closure will produce the modeled delay, or that a closure decision is justified. That distinction is the central finding of the defense.
