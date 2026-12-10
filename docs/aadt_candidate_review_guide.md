# AADT Candidate Review Guide

## What this review is for

The [candidate list](../data/processed/aadt_validation_spot_check.csv) contains 20 road sections with the largest differences between the AADT and modeled-worker **rankings** at the 30 m match tolerance. These rows are prompts to check the source match and understand the differences. They do not prove that the model or the AADT data is wrong.

For a side-by-side view, open the [updated AADT candidate review workbook](../data/processed/aadt_candidate_review_updated.xlsx). Its `Candidates` tab compares AADT section descriptions, UDOT route snapshot descriptions, nearby OSM road labels, model counts, and map links. `OSM Segment Matches` lists each modeled road segment found within the 30 m matching corridor. `Start Here` explains the fields and limitations, including the current verification blocker.

## Current verification status

An AI-assisted first-pass inspection of all 20 current OpenStreetMap map links was performed on 2026-12-09; provisional statuses and evidence notes are recorded in the workbook. This is not student verification or independent validation. The clean OSM refresh attempts on 2026-12-04 and 2026-12-07 stopped after Overpass returned HTTP 502 capacity errors and did not promote staged outputs. OSM labels in the workbook come from saved project geometry, while the map links show current data; the two may differ. Treat `Possible mismatch` rows as prompts for further checking and leave unresolved cases `Unclear`.

AADT is vehicles per day, while the model counts workers using a road on a typical weekday. The model excludes local streets and some trips, including through trips. The values are not expected to match directly, and this comparison does not validate closure delays.

## Checks for each row

1. **Check the road identity.** Compare `description` (the AADT section description) with `route_snapshot_description` (the saved UDOT route-measure description). Check `route_id`, `begin_milepoint`, and `end_milepoint`. Do the descriptions and milepoints refer to the same road section? Different names may be legitimate, so use the route and location rather than names alone.
2. **Check the location.** Use the UDOT route ID and milepoints to locate the section. Compare it with the nearby modeled OSM road or roads. Ask whether the model matched the intended road, or whether the 30 m buffer may have included a nearby or parallel road.
3. **Explain the difference if possible.** A high AADT and low modeled-worker count can be plausible because AADT includes many kinds of trips, while this model represents a limited set of work trips on modeled roads. A zero model value is not automatically an error.
4. **Record what you found.** Choose one status and write a short reason:
   - `plausible`: the road section appears to match; the difference may be explained by the model's scope.
   - `possible mismatch`: the route, milepoints, or nearby modeled road appear inconsistent.
   - `unclear`: there is not enough evidence to decide.

For each row, note what you checked (for example, the UDOT route snapshot, a map, or the modeled road geometry). The workbook provides `Review status` and `Review notes` fields. Save a separate copy before regenerating the workbook, because generation overwrites it.

## A couple of rows to examine carefully

- Stations `035-3430` and `035-3431` use route ID `0085PM`. Their AADT descriptions say **Redwood Rd** and **Porter Rockwell Blvd**, while the saved route snapshot describes `0085PM` as **Mountain View Corridor Highway**. Both rows also have zero modeled baseline workers. Check the route location and history before deciding whether this is a match problem or a model limitation.
- Station `049-0135` is labeled **South Santaquin** and has a high AADT count. The saved route snapshot identifies its route as I-15. Check where the station section falls relative to the modeled county network; the model's treatment of through trips may help explain a large difference.

These are review prompts, not pre-judged errors.

## Candidate checklist

Record a status and a note for every candidate in the workbook. The full descriptions, milepoints, counts, and rankings are also in the linked CSV above.

| Station | Route ID | Status | Note / evidence checked |
|---|---|---|---|
| 049-2375 | 2839PM |  |  |
| 035-3430 | 0085PM |  |  |
| 035-3431 | 0085PM |  |  |
| 049-2665 | 2929PM |  |  |
| 035-5075 | 2057PM |  |  |
| 035-5080 | 2057PM |  |  |
| 049-2465 | 2852PM |  |  |
| 035-5030 | 2046PM |  |  |
| 049-2750 | 2939PM |  |  |
| 049-2460 | 2851PM |  |  |
| 049-1664 | 2822PM |  |  |
| 049-1523 | 2983PM |  |  |
| 049-0135 | 0015PM |  |  |
| 049-1057 | 2878PM |  |  |
| 049-2715 | 2935PM |  |  |
| 049-2775 | 2943PM |  |  |
| 035-5665 | 2927PM |  |  |
| 049-2690 | 2931PM |  |  |
| 049-1012 | 2825PM |  |  |
| 049-2550 | 2891PM |  |  |

It is fine to leave a row `unclear` and record why. Do not change the results or describe the AADT comparison as validation based on this review.
