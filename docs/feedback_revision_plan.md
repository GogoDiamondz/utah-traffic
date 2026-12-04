# Feedback, Responsibility, and Revision Plan

This is a technical revision plan. Owners and decision authority must be confirmed by the student
or project owner; this document does not invent them.

## Expected consequences

- High closure scores may attract attention to roads that lack modeled alternatives.
- Boundary-affected scores may be distorted by gateway concentration.
- Stranded-worker counts may be interpreted as real-world disruption despite data and graph limits.
- AADT rank agreement may be mistaken for direct validation.

## Monitoring

For future revisions, monitor source hashes, join failures, test counts, rank stability, and provenance
caveats. Preserve the reproducibility manifest and rerun `python run_project.py check`.

## Contestability

Keep segment IDs, source rows, route sections, and excluded candidates inspectable. Publish assumptions
and provide a ranked table and filtered map so claims can be challenged without rerunning the model.

## Ownership and escalation

- Technical operators own reruns and manifest integrity.
- A Utah County transportation decision owner must approve operational use.
- Stop escalated use when sources change, route outputs conflict with field evidence, or a rebuild
  introduces unresolved provenance.

## Correction and supersession

Correct code or data at its producer, add a focused regression test, rerun the full check, refresh all
hashes, and record the new git commit and status. Never overwrite prior evidence without retaining the
corrected artifact, reason, and supersession date.

## Retirement triggers

Retire the model package when source contracts expire, the network or demand year is no longer relevant,
the Overpass/OSM boundary source cannot be reproduced, or a decision requires conditions not represented
by the free-flow work-trip model.
