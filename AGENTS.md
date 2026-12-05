# Instructions for AI coding agents

## Project context

This repository contains a Utah County road-criticality demonstration project. It aggregates 2023 LODES origin-destination commute data, builds a major-road network from OpenStreetMap, estimates free-flow travel times, and uses weighted shortest paths to estimate the effects of closing each modeled road segment. The Streamlit app presents the results on an interactive map.

This is a deterministic graph-based scenario analysis, not a trained predictive model. Current results are demonstration outputs, not validated transportation findings. Read `README.md` and the relevant design or source files before making claims about the project. Preserve documented caveats about gateway assignment, excluded local roads, free-flow assumptions, data provenance, and validation gaps.

## Semester project requirements and rubric

The final-semester project portfolio and defense is due Friday, December 11, 2026 at 11:59 p.m. Mountain Time. The assignment describes a “ten top-level deliverables” contract, but the supplied contract numbers eight sections. The eight numbered deliverables and the complete rubric below reproduce the supplied assignment; do not invent two additional deliverables. The complete submission also calls for a reproducible package, a 1,500–2,000 word written defense, supporting assets, and a five-minute video.

### Final portfolio contract

1. **Reproducible project package**
   - Clear entry point and run instructions.
   - Frozen or retrievable inputs permitted by the data contract.
   - Dependency and environment record.
   - Deterministic seeds where appropriate.
   - Code, queries, tests, and generated artifacts.
   - No secret credentials or sensitive data.
2. **Concise system report:** Organize the report around the consequential question, claims, alternatives, and decision—not the chronological list of assignments.
3. **System charter and artifact registry:** Include the required charter, stable identifiers, versions, statuses, dependencies, owners, uses, and locations.
4. **Observation, semantics, and representation package:** Include or link the domain boundary, provenance inventory, immutable-source record, dictionary, ontology, relational representation, and materially different second representation.
5. **Evidence and reasoning package:** Include the exploratory audit, explanatory evidence, baseline, primary model or approved equivalent, evaluation, uncertainty, failure limits, and causal question.
6. **Simulation, alternatives, and decision package:** Include model purpose, represented world, verification, validation evidence, sensitivity, objectives, constraints, tradeoffs, recommendation, and decision owner.
7. **Bounded AI package:** Include AI purpose, context and semantic dependencies, interface and skill versions where applicable, evaluation cases, authorization envelope, observable trace, red-team result, regression cases, and AI-assistance log.
8. **Feedback, responsibility, and revision plan:** Include expected consequences, monitoring design, contestability, ownership, stop and escalation conditions, correction procedure, version supersession, and retirement triggers.

### Rubric: Final Portfolio — Knowledge System and Individual Defense

| Criterion | Full-credit description | Points |
|---|---|---:|
| **Domain and observation** | Bounded consequential question; decision owner and affected parties; defensible observation process, provenance, selection, quality, and limits. | 15 |
| **Semantics and representation** | Correct dictionary, ontology, units, identity, time, relational and alternate representations; translation losses made visible. | 15 |
| **Reasoning and uncertainty** | Exploration, warranted claims, baseline, appropriate model or equivalent, held-out evaluation, uncertainty, causal discipline, failure cases, and honest limits. | 20 |
| **Simulation and alternatives** | Model purpose and represented world; verification, validation evidence, replications, sensitivity, objectives, constraints, and meaningful tradeoffs. | 15 |
| **Decision, action, and responsibility** | Recommendation distinguished from authority and action; legitimate decision owner; expected consequences, monitoring, contestability, stopping, correction, and revision. | 15 |
| **Integration and reproducibility** | Stable registry, working versions and links, reproducible package, backward and forward trace, join tests, controlled failure, and repair or bounded unresolved gap. | 10 |
| **Communication and written defense** | Concise 1,500–2,000 word defense, legible evidence assets, focused five-minute video, individual mastery, and precise claims without decorative certainty. | 10 |
| **Total** |  | **100** |

## Scope and authorship

- The student owns and will complete the final portfolio narrative, 1,500–2,000 word written defense, supporting assets, and five-minute video after the code work. Agents should focus on code and technical evidence; do not create or write those student-authored deliverables unless the student explicitly asks for help with a specific component.
- Do not claim personal verification, authorship, decisions, or understanding on the student's behalf. Clearly distinguish generated analysis from student-reviewed or student-verified work.
- Help with project code, tests, reproducibility, data dictionaries, provenance, evaluation, limitations, and other technical evidence when asked. Do not create portfolio artifacts or restructure the project solely to satisfy the rubric without the student's request.
- Treat the assignment and rubric as context and constraints, not evidence that a requirement has already been met. Mark uncompleted, uncertain, or unverified work honestly.

## Working requirements

- Make small, task-scoped changes and preserve existing behavior unless the request calls for a change.
- Ground explanations and results in inspected code, source data, tests, or executed analysis. Never invent results, validation, provenance, citations, or stakeholder approval.
- Preserve reproducibility: record meaningful input versions and assumptions, use deterministic behavior where appropriate, and update directly related run instructions when pipeline behavior changes.
- Keep secrets and sensitive data out of source control. Follow `.gitignore`; do not commit local environments, caches, or intermediate artifacts unless explicitly requested.
- Respect source licenses and service terms. In particular, retain OpenStreetMap attribution and follow the tile service usage policy documented in `README.md`.
- Do not repeatedly retry a public data endpoint after it reports capacity or queue-full errors. Stop, document the blocker, and do not silently switch sources; obtain a permitted, reproducible source before changing provenance.
- Run the smallest relevant tests or checks after code changes and report what was and was not verified.

## Recorded technical status

- The routed-sanity suite covers the synthetic dead-end, parallel-alternative, nonnegative-delay, no-op baseline, rerouting, stranded-worker, and bidirectional-closure cases.
- OSM `ref` tags identify I-15 segments among the highest-ranked saved results, but this is a snapshot check and not external validation.
- The tie perturbation modifies `routing_weight` for route selection only. Reported delay metrics must sum unperturbed `travel_time` attributes along selected paths. A code change to metric semantics requires invalidating old closure checkpoints and regenerating dependent results.
- Current closure and AADT outputs have been regenerated using elapsed-time metric semantics; sensitivity outputs are being regenerated before their prior rank comparisons are reused.
- A clean, endpoint-isolated OSM rebuild remains blocked by public Overpass capacity/queue errors. Do not retry repeatedly or change provenance without the student's approval and a reproducible permitted source.
- A controlled refresh attempt was made on 2026-12-04. It used one staged Overpass attempt, failed with HTTP 502 capacity/queue-full, preserved live artifacts, and promoted no staged output.
- Refresh promotion prepares all replacement files before updating live paths and attempts rollback if a later replacement fails; rollback failures are reported and recovery backups retained. This is not a filesystem-wide atomic switch.
- Do not claim that AADT validates closure criticality. AADT comparison is a rank-level screening comparison using different units and source dates.
- AADT work is complete only with the rank results, tolerance sensitivity, generated plots, and an explicit hand-review status. A deterministic spot-check CSV identifies candidates but does not prove hand verification.
- The map/report surface should distinguish core segments from boundary-effect segments, surface saved evidence summaries, and preserve the mixed-provenance rebuild caveat.
- A reproducibility manifest is technical evidence: it records hashes and environment state but does not validate external data or source provenance.
- Use `python run_project.py check` as the final local package check; use `python run_project.py app` only to launch the demonstration interface.
- Use `python run_project.py refresh-osm` for a staged, single-attempt OSM refresh. It must preserve live artifacts until staged network, demand, criticality, and AADT checks pass.
- The bounded-AI evidence and feedback/revision plan are technical support evidence, not student-authored portfolio conclusions.
- Update this status section when a technical milestone, blocker, or verification result materially changes.
