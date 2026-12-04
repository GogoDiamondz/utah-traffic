# Bounded AI Package

This document defines the technical authorization envelope for AI assistance in this repository.
It is supporting evidence, not a statement that the student has personally verified every result.

## Purpose

AI assistance may inspect, implement, test, and document code and technical evidence. It may not:

- author the student's final written defense or five-minute video narrative;
- claim personal verification or stakeholder authorization;
- fabricate model results, source provenance, or test outcomes; or
- silently replace unavailable data with placeholders.

## Context dependencies

Agents must read `AGENTS.md`, `README.md`, the relevant source file, tests, and the project design
guide before changing or interpreting the model. `AGENTS.md` is the durable repository instruction
surface. Interface and skill versions should be recorded when available and marked unknown otherwise.

## Authorization envelope

Permitted routine actions:

- read files and execute local commands;
- edit code, tests, documentation, and generated technical artifacts;
- run tests and reproducibility checks; and
- stop and document public-endpoint failures.

Student confirmation is required before:

- changing source provenance or network providers;
- committing or pushing;
- representing agent work as student-authored or student-verified work; and
- retrying a public endpoint after repeated capacity or queue failures.

## Observable trace

Repository trace includes git commit history, worktree status, tests, manifest hashes, and the
machine-readable `data/processed/bounded_ai_evidence.json` artifact. The artifact is not a substitute
for a student-authored AI-assistance log.

## Evaluation and red-team outcomes

The regression suite covers routing sanity, tie sensitivity, gateway sensitivity, AADT matching,
manifest integrity, and entry-point behavior. Red-team review identified and corrected or disclosed:

- the difference between `routing_weight` and elapsed `travel_time`;
- unit mismatch in AADT versus worker-volume comparison;
- the mixed-endpoint OSM provenance caveat;
- and the distinction between agent changes and student verification.

## Stop conditions

Stop and disclose when source provenance is uncertain, generated results cannot be reproduced,
tests fail, a public endpoint repeatedly rejects requests, or a requested claim exceeds the evidence.
