"""Build a cross-source workbook for reviewing AADT matching candidates."""
from __future__ import annotations

import argparse
import importlib.util
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import pandas as pd
import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[1]
PROJECTED_CRS = "EPSG:26912"
GEOGRAPHIC_CRS = "EPSG:4326"

CANDIDATE_COLUMNS = (
    "Station ID",
    "AADT Route ID",
    "AADT section description",
    "Begin milepoint",
    "End milepoint",
    "AADT vehicles/day",
    "Modeled workers (30 m match)",
    "Matched OSM segment count",
    "AADT rank",
    "Modeled-worker rank",
    "Absolute rank gap",
    "UDOT route snapshot description",
    "OSM road labels in 30 m match",
    "Map latitude",
    "Map longitude",
    "Open OSM map",
    "Review status",
    "Review notes",
)

OSM_COLUMNS = (
    "Station ID",
    "AADT Route ID",
    "AADT section description",
    "OSM segment ID",
    "OSM road name",
    "OSM road class",
    "Modeled baseline workers",
    "Modeled added person-minutes",
    "Modeled stranded workers",
    "Road length inside 30 m corridor (m)",
)


def _load_validator():
    module_path = ROOT / "src" / "05_validate_aadt.py"
    spec = importlib.util.spec_from_file_location("aadt_validation", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load AADT validation helpers: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _native(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def _build_review_rows(config_path: Path, candidate_path: Path) -> tuple[list[dict], list[dict]]:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    paths = config["paths"]
    validator = _load_validator()
    candidates = pd.read_csv(candidate_path, dtype={"station": str, "route_id": str})
    routes = validator._read_route_features(ROOT / paths["aadt_routes"])
    county = (
        gpd.read_file(ROOT / paths["aadt_boundary"])
        .to_crs(PROJECTED_CRS)
        .geometry.union_all()
    )
    roads = gpd.read_file(ROOT / paths["geometry"]).to_crs(PROJECTED_CRS)
    metrics = pd.read_csv(ROOT / paths["criticality"], dtype={"seg_id": str})
    roads["seg_id"] = roads["seg_id"].astype(str)
    metrics["seg_id"] = metrics["seg_id"].astype(str)
    roads = roads.merge(
        metrics[
            ["seg_id", "baseline_volume", "added_person_minutes", "stranded_workers"]
        ],
        on="seg_id",
        how="left",
        validate="one_to_one",
    )

    candidate_rows = []
    osm_rows = []
    for candidate in candidates.to_dict(orient="records"):
        route_id = str(candidate["route_id"])
        route = routes.get(route_id)
        if route is None:
            raise ValueError(f"Candidate route ID is missing from route snapshot: {route_id}")
        section = validator._section_geometry(
            route["geometry"],
            candidate["begin_milepoint"],
            candidate["end_milepoint"],
            county,
        )
        if section is None:
            raise ValueError(
                f"Candidate section has no county geometry: "
                f"{candidate['station']} ({route_id})"
            )

        corridor = section.buffer(30, cap_style=2)
        road_labels = defaultdict(float)
        positions = sorted(roads.sindex.query(corridor, predicate="intersects"))
        matched_count = 0
        for position in positions:
            road = roads.iloc[int(position)]
            corridor_length = road.geometry.intersection(corridor).length
            if corridor_length <= 0:
                continue
            matched_count += 1
            name = road["name"]
            highway = road["highway"]
            road_name = str(name) if pd.notna(name) and str(name).strip() else "(unnamed)"
            road_class = str(highway) if pd.notna(highway) else "(unknown class)"
            label = f"{road_name} [{road_class}]"
            road_labels[label] += corridor_length
            osm_rows.append({
                "Station ID": candidate["station"],
                "AADT Route ID": route_id,
                "AADT section description": candidate["description"],
                "OSM segment ID": road["seg_id"],
                "OSM road name": road_name,
                "OSM road class": road_class,
                "Modeled baseline workers": _native(road["baseline_volume"]),
                "Modeled added person-minutes": _native(road["added_person_minutes"]),
                "Modeled stranded workers": _native(road["stranded_workers"]),
                "Road length inside 30 m corridor (m)": round(corridor_length, 1),
            })
        expected_count = int(candidate["matched_osm_segments_30m"])
        if matched_count != expected_count:
            raise ValueError(
                f"OSM match count changed for station {candidate['station']}: "
                f"expected {expected_count}, got {matched_count}"
            )

        map_point = gpd.GeoSeries(
            [section.representative_point()],
            crs=PROJECTED_CRS,
        ).to_crs(GEOGRAPHIC_CRS).iloc[0]
        latitude = round(float(map_point.y), 6)
        longitude = round(float(map_point.x), 6)
        map_url = (
            "https://www.openstreetmap.org/"
            f"?mlat={latitude}&mlon={longitude}#map=16/{latitude}/{longitude}"
        )
        candidate_rows.append({
            "Station ID": candidate["station"],
            "AADT Route ID": route_id,
            "AADT section description": candidate["description"],
            "Begin milepoint": _native(candidate["begin_milepoint"]),
            "End milepoint": _native(candidate["end_milepoint"]),
            "AADT vehicles/day": _native(candidate["aadt_vehicles_per_day"]),
            "Modeled workers (30 m match)": _native(
                candidate["model_baseline_workers_30m"]
            ),
            "Matched OSM segment count": matched_count,
            "AADT rank": _native(candidate["aadt_rank"]),
            "Modeled-worker rank": _native(candidate["baseline_volume_rank"]),
            "Absolute rank gap": _native(candidate["absolute_baseline_rank_gap"]),
            "UDOT route snapshot description": route["description"],
            "OSM road labels in 30 m match": "; ".join(
                label for label, _ in sorted(
                    road_labels.items(),
                    key=lambda item: (-item[1], item[0]),
                )
            ),
            "Map latitude": latitude,
            "Map longitude": longitude,
            "Open OSM map": map_url,
            "Review status": None,
            "Review notes": None,
        })

    return candidate_rows, osm_rows


def _add_table(worksheet, rows: list[dict], columns: tuple[str, ...], name: str) -> None:
    worksheet.append(columns)
    for row in rows:
        worksheet.append([row.get(column) for column in columns])
    if rows:
        table = Table(
            displayName=name,
            ref=f"A1:{get_column_letter(len(columns))}{len(rows) + 1}",
        )
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        worksheet.add_table(table)
    worksheet.freeze_panes = "A2"
    worksheet.row_dimensions[1].height = 32
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for column_cells in worksheet.columns:
        column_letter = get_column_letter(column_cells[0].column)
        header = str(column_cells[0].value or "")
        maximum = max(
            [len(str(cell.value)) for cell in column_cells[1:] if cell.value is not None]
            + [len(header)]
        )
        worksheet.column_dimensions[column_letter].width = min(max(maximum + 2, 14), 54)
        for cell in column_cells[1:]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def write_review_workbook(
    output_path: Path,
    candidate_rows: list[dict],
    osm_rows: list[dict],
) -> None:
    workbook = Workbook()
    instructions = workbook.active
    instructions.title = "Start Here"
    instruction_rows = [
        ("Purpose", "Compare what the AADT workbook, UDOT route snapshot, and modeled OSM roads say about each candidate section."),
        ("Current verification status", "No candidate has been verified against a current map. The clean OSM refresh attempt on 2026-12-04 stopped after Overpass returned HTTP 502 and reported a full request queue. OSM labels here come from saved project geometry and do not resolve its provenance caveat."),
        ("Candidates tab", "One row per station. Compare AADT section description, route snapshot description, nearby OSM road labels, model counts, and map link."),
        ("OSM Segment Matches tab", "One row per OSM segment intersecting the station section's 30 m corridor. The listed road length is inside the buffer, not proof the segment is the same road."),
        ("Map links", "Links open the current OpenStreetMap map at an approximate point on the station section and require internet access. The live map may differ from the saved OSM network snapshot."),
        ("Review", "Choose Plausible, Possible mismatch, or Unclear in the Candidates tab and write what you checked in Review notes. The workbook does not mark any candidate as verified."),
        ("Interpretation", "AADT counts vehicles per day; modeled baseline volume counts workers on modeled roads. Large differences can be plausible and do not validate closure delays."),
        ("Source files", "AADT: data/raw/udot_aadt_history_2023.xlsx. UDOT route snapshot: data/raw/udot_routes_alrs_county_bbox_2026-12-04.json. OSM road geometry: data/processed/edge_geometry.geojson."),
    ]
    instructions.append(("Review workbook guide", ""))
    instructions["A1"].font = Font(bold=True, size=16, color="FFFFFF")
    instructions["A1"].fill = PatternFill("solid", fgColor="1F4E78")
    instructions["A1"].alignment = Alignment(vertical="center")
    instructions.row_dimensions[1].height = 28
    for label, text in instruction_rows:
        instructions.append((label, text))
        row_index = instructions.max_row
        instructions.cell(row_index, 1).font = Font(bold=True, color="1F1F1F")
        instructions.cell(row_index, 1).fill = PatternFill("solid", fgColor="D9EAF7")
        instructions.cell(row_index, 1).alignment = Alignment(vertical="top", wrap_text=True)
        instructions.cell(row_index, 2).alignment = Alignment(vertical="top", wrap_text=True)
        instructions.row_dimensions[row_index].height = (
            72 if label == "Current verification status" else 42
        )
    instructions.column_dimensions["A"].width = 22
    instructions.column_dimensions["B"].width = 105
    instructions.freeze_panes = "A2"

    candidates = workbook.create_sheet("Candidates")
    _add_table(candidates, candidate_rows, CANDIDATE_COLUMNS, "CandidateReview")
    status_column = CANDIDATE_COLUMNS.index("Review status") + 1
    status_validation = DataValidation(
        type="list",
        formula1='"Plausible,Possible mismatch,Unclear"',
        allow_blank=True,
    )
    candidates.add_data_validation(status_validation)
    status_validation.add(
        f"{get_column_letter(status_column)}2:"
        f"{get_column_letter(status_column)}{len(candidate_rows) + 1}"
    )
    map_column = CANDIDATE_COLUMNS.index("Open OSM map") + 1
    for row_index in range(2, len(candidate_rows) + 2):
        cell = candidates.cell(row_index, map_column)
        if cell.value:
            cell.hyperlink = cell.value
            cell.value = "Open OSM map"
            cell.style = "Hyperlink"

    osm_matches = workbook.create_sheet("OSM Segment Matches")
    _add_table(osm_matches, osm_rows, OSM_COLUMNS, "OsmSegmentMatches")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)


def build_review_workbook(config_path: Path, output_path: Path) -> None:
    candidate_path = ROOT / "data" / "processed" / "aadt_validation_spot_check.csv"
    if not candidate_path.is_file():
        raise FileNotFoundError(f"AADT candidate list does not exist: {candidate_path}")
    candidate_rows, osm_rows = _build_review_rows(config_path, candidate_path)
    write_review_workbook(output_path, candidate_rows, osm_rows)
    print(f"AADT candidate review workbook: {output_path}")
    print(f"Candidates={len(candidate_rows)}; matched OSM segments={len(osm_rows)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "processed" / "aadt_candidate_review_updated.xlsx",
    )
    arguments = parser.parse_args()
    build_review_workbook(arguments.config, arguments.output)
