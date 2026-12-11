# Video and Written Defense Planning Notes

These notes are an outline for the student's own five-minute video and 1,500–2,000 word written defense. They are prompts, not a drafted defense. Distinguish student-reviewed conclusions from agent-generated code, tests, and analysis.

## Current technical status to describe accurately

- The project is a deterministic graph-based scenario analysis, not a trained predictive model.
- The package check passed: 32 tests, five subtests, the reproducibility manifest check, and the bounded-AI evidence check. Pytest emitted a cache-permission warning that did not prevent the checks from passing.
- Current processed results contain 4,278 criticality rows and matching segment geometry.
- The current results are demonstrations, not validated transportation findings. The OSM cache may have reused responses across Overpass endpoints. The clean endpoint-isolated rebuild was blocked by Overpass capacity/queue errors; the existing outputs were not refreshed.
- The AADT comparison is a provisional rank-level screening comparison. AADT measures vehicles per day while the model measures workers, the source dates differ, and spatial matching depends on tolerance. It does not validate closure criticality.
- A list of 20 AADT sections is provided for human review, but the candidate list alone does not show that a human reviewed or verified them.
- Sensitivity analyses examine specific assumptions on the saved network and demand artifacts. Their stability findings do not establish that the inputs, speed assumptions, gateways, or impacts are accurate.

## Five-minute video outline

| Time | Required focus | What it means for this project | Evidence to show |
|---|---|---|---|
| 0:00–0:40 | Question, owner, affected party, boundary | State the question: which modeled road segments would add the most weekday commute time if closed? Explain who might use the information, who could be affected, and the scope: selected Utah County roads and a defined subset of work trips. “Owner” means the person or organization responsible for a real decision; do not imply agency approval if none is established. | A short title/question slide or the map with the modeled boundary. Name the decision owner only if confirmed. |
| 0:40–1:20 | Observation, provenance, semantics, representation | Explain the inputs and how they become a graph and trips: LODES work-trip data, OSM-derived road geometry, and UDOT AADT/route data. Provenance is where data came from and when; semantics are what fields and units mean; representation is how the project models trips, roads, and segments. AADT is vehicles/day; baseline volume is modeled workers on a typical weekday. | Input/source summary and a simple view of the road graph or data dictionary. |
| 1:20–2:10 | Central claim and uncertainty | State the limited claim: the code estimates changes in modeled free-flow commute time for hypothetical one-segment-at-a-time closures. This is deterministic scenario analysis, not a trained prediction. Current outputs are demonstrations, not validated transportation findings. Mention relevant uncertainty such as network provenance, gateway assignment, excluded local roads, and free-flow assumptions. | Select one segment in the app and show its added person-minutes, baseline volume, stranded workers, and boundary flag. Explain that stranded workers are reported separately, not assigned an artificial delay penalty. |
| 2:10–3:00 | Causal question, simulation, alternatives, tradeoffs | Describe the what-if question: what happens to modeled trips if one segment is unavailable? The simulation removes it and recalculates routes. Compare reasonable next steps, such as keeping the work at demo scope until a clean network rebuild or gathering stronger local evidence. The simulation alone does not establish real traffic effects or authorize a road decision. | A closure scenario or routing diagram, plus a concise comparison of options and their tradeoffs. |
| 3:00–3:50 | Bounded AI, authorization, evaluation or red team | Explain what AI assistance was allowed to do (inspect code, implement changes, run checks, document technical evidence) and what it cannot claim (student verification, invented results, or stakeholder approval). Tests demonstrate behavior only in the cases they cover; they do not validate real-world impacts. | The bounded-AI authorization summary and one concrete routing sanity test or evaluation case. |
| 3:50–4:35 | Two-way trace and controlled failure | Two-way trace means following an output back to its inputs, assumptions, and code, and following an input forward to dependent outputs. Controlled failure means detecting a problem and stopping without disguising it or damaging usable results. The staged OSM refresh is an example: Overpass returned HTTP 502, staged outputs were not promoted, and live artifacts were preserved. | Artifact registry or manifest, then the refresh failure status showing no promotion and preserved live artifacts. |
| 4:35–5:00 | Supported status, limitation, revision trigger | End with what the project currently supports, its most important limitation, and what would require revisiting the result. A clean, reproducible network rebuild and further review are needed before interpreting closure scores as transportation findings. A revision trigger is a condition that means stop relying on a result until it is investigated, such as changed source provenance or conflict with stronger evidence. | One concise status/limitations slide and the next evidence needed. |

Use the evidence column as a menu, not a requirement to show every artifact. Keep the distinction clear between student-reviewed conclusions and agent-generated code, tests, and notes. The project is a demonstration; that framing limits the claims but does not make data mismatches or unresolved evidence irrelevant.

A concise, editable-in-source browser slide deck for this outline is available at [defense_video_slides.html](./defense_video_slides.html). Open it in a browser and use the arrow keys or on-screen controls; browser print can save it as a PDF.

## Written defense outline (1,500–2,000 words)

Organize the defense around claims and evidence rather than a chronological project history. Allocate word counts after drafting so the total remains in range.

1. **Question, decision context, and scope** — State the consequential question, who could use the information, who is affected, and why the model does not itself authorize a closure decision.
2. **Observation and representation** — Describe LODES `JT00` jobs, OD aggregation, handling of intra-tract and through trips, tract centers, modeled road boundary, gateways, segment identity, units, and excluded local streets. Explain what these choices omit.
3. **Model and baseline** — Explain free-flow edge times, baseline routing, closure semantics, score definitions, and the separation of tie-breaking routing weights from reported elapsed-time delays.
4. **Verification and evidence** — Summarize the automated check and synthetic routing cases. Present the I-15 ranking observation only as a snapshot sanity check, not external validation.
5. **Validation, sensitivity, and uncertainty** — Report the AADT rank comparisons and matching tolerances with caveats. Summarize speed, gateway assignment, gateway-grouping, and tie-break sensitivities. State which assumptions changed and which stayed fixed.
6. **Failure limits and current blocker** — Explain the mixed-endpoint OSM cache caveat, the failed clean refresh, lack of independent confirmation, and possible effects of gateways, tract aggregation, and omitted local roads. State why current scores remain provisional.
7. **Alternatives and decision responsibility** — Consider options such as waiting for a reproducible network source, limiting claims to a demonstration, or gathering stronger local evidence. Identify who would need authority and what evidence should prompt further review.
8. **Revision and accountability** — Describe monitoring, contestability, correction and supersession, stop conditions, and circumstances that would trigger retirement of the analysis.

## Evidence language to keep claims calibrated

- **Automated tests** show code behavior on specified cases.
- **Sensitivity analyses** show ranking stability to specified perturbations of saved inputs.
- **AADT comparison** provides a provisional rank-level screening comparison.
- **None of these currently establishes causal accuracy or validates real-world closure impacts.**

Before submission, check every numeric claim against the current generated summary files and distinguish your own review from agent-generated checks or notes.

## Supporting project references

- [Project README](../README.md)
- [Artifact registry](../docs/artifact_registry.md)
- [AADT candidate review guide](../docs/aadt_candidate_review_guide.md)
- [Feedback and revision plan](../docs/feedback_revision_plan.md)
- [Bounded AI package](../docs/bounded_ai_package.md)
