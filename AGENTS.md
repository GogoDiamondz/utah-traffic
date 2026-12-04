# Instructions for AI coding agents

## Project context

This repository contains a Utah County road-criticality demonstration project. It aggregates 2023 LODES origin-destination commute data, builds a major-road network from OpenStreetMap, estimates free-flow travel times, and uses weighted shortest paths to estimate the effects of closing each modeled road segment. The Streamlit app presents the results on an interactive map.

This is a deterministic graph-based scenario analysis, not a trained predictive model. Current results are demonstration outputs, not validated transportation findings. Read `README.md` and the relevant design or source files before making claims about the project. Preserve documented caveats about gateway assignment, excluded local roads, free-flow assumptions, data provenance, and validation gaps.

## Semester project context

The project is intended to support a final-semester portfolio and defense due Friday, December 11, 2026 at 11:59 p.m. Mountain Time. The assignment calls for a reproducible project package, a concise system report, a system charter and artifact registry, observation and representation materials, evidence and reasoning, simulation and alternatives, bounded-AI documentation, and a feedback/responsibility/revision plan. The complete submission also includes a 1,500–2,000 word written defense, supporting assets, and a five-minute video.

The rubric emphasizes:

- Domain and observation: bounded consequential question, decision owner, affected parties, provenance, data quality, and limits (15 points).
- Semantics and representation: dictionary, ontology, units, identity, time, relational and alternate representations, and visible translation losses (15 points).
- Reasoning and uncertainty: exploration, warranted claims, baseline, appropriate model, held-out evaluation, uncertainty, causal discipline, and failure cases (20 points).
- Simulation and alternatives: model purpose, represented world, verification, validation, replication, sensitivity, objectives, constraints, and tradeoffs (15 points).
- Decision and responsibility: recommendation versus authority, decision owner, consequences, monitoring, contestability, stopping, correction, and revision (15 points).
- Integration and reproducibility: registry, versions and links, reproducible package, traceability, join tests, controlled failure, and repair or bounded gaps (10 points).
- Communication and defense: concise written defense, evidence assets, focused video, individual mastery, and precise claims (10 points).

## Scope and authorship

- The student will write the final portfolio narrative, written defense, and video. Do not write, submit, or represent these as the student's work unless the student explicitly asks for help with a specific component.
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
