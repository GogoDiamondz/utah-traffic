"""Compare modeled baseline commute volumes with UDOT AADT station counts."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from shapely.geometry import LineString
from shapely.ops import unary_union
import yaml


ROOT = Path(__file__).resolve().parents[1]
TOLERANCES_M = (15, 30, 50)
MEASURE_TOLERANCE_MILES = 1e-5


def _read_route_features(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    features = data.get("features")
    if not isinstance(features, list):
        raise ValueError(f"Route snapshot must contain a feature list: {path}")
    routes = {}
    for feature in features:
        attributes = feature.get("attributes", {})
        route_id = str(attributes.get("ROUTE_ID", ""))
        geometry = feature.get("geometry")
        if not route_id or not isinstance(geometry, dict) or not geometry.get("paths"):
            raise ValueError("Route snapshot has a feature missing ROUTE_ID or measured paths")
        if route_id in routes:
            raise ValueError(f"Route snapshot contains duplicate route ID: {route_id}")
        if not geometry.get("hasM", False):
            raise ValueError(f"Route {route_id} does not contain M values")
        routes[route_id] = {
            "geometry": geometry,
            "description": str(attributes.get("ROUTE_DESC", "")),
        }
    return routes


def _measure_intervals(paths: list, begin: float, end: float) -> list[LineString]:
    lower, upper = sorted((float(begin), float(end)))
    if not math.isfinite(lower) or not math.isfinite(upper) or upper <= lower:
        raise ValueError(f"Invalid route measure interval: {begin!r} to {end!r}")

    segments = []
    for path in paths:
        for first, second in zip(path, path[1:]):
            if len(first) < 3 or len(second) < 3:
                raise ValueError("Route coordinates must include x, y, and M values")
            first_m, second_m = float(first[2]), float(second[2])
            if not math.isfinite(first_m) or not math.isfinite(second_m):
                raise ValueError("Route geometry contains a non-finite M value")
            if first_m != second_m:
                segments.append((path, first, second, min(first_m, second_m), max(first_m, second_m)))

    coverage = sorted((segment[3], segment[4]) for segment in segments)
    covered_to = lower
    for interval_start, interval_end in coverage:
        if interval_end < covered_to - MEASURE_TOLERANCE_MILES:
            continue
        if interval_start > covered_to + MEASURE_TOLERANCE_MILES:
            break
        covered_to = max(covered_to, interval_end)
        if covered_to >= upper - MEASURE_TOLERANCE_MILES:
            break
    if covered_to < upper - MEASURE_TOLERANCE_MILES:
        raise ValueError(f"Route M values do not cover interval {lower} to {upper}")

    def interpolate(first, second, measure):
        first_m, second_m = float(first[2]), float(second[2])
        fraction = (measure - first_m) / (second_m - first_m)
        return (
            float(first[0]) + fraction * (float(second[0]) - float(first[0])),
            float(first[1]) + fraction * (float(second[1]) - float(first[1])),
        )

    result = []
    for path in paths:
        current = []
        for first, second in zip(path, path[1:]):
            first_m, second_m = float(first[2]), float(second[2])
            segment_low, segment_high = sorted((first_m, second_m))
            if segment_high < lower or segment_low > upper or first_m == second_m:
                if len(current) >= 2:
                    result.append(LineString(current))
                current = []
                continue

            clipped_low = max(lower, segment_low)
            clipped_high = min(upper, segment_high)
            if first_m < second_m:
                start = interpolate(first, second, clipped_low)
                finish = interpolate(first, second, clipped_high)
            else:
                start = interpolate(first, second, clipped_high)
                finish = interpolate(first, second, clipped_low)

            if current and math.dist(current[-1], start) <= 1e-6:
                if math.dist(current[-1], finish) > 1e-6:
                    current.append(finish)
            else:
                if len(current) >= 2:
                    result.append(LineString(current))
                current = [start, finish]

        if len(current) >= 2:
            result.append(LineString(current))

    if not result:
        raise ValueError(f"Could not construct geometry for interval {lower} to {upper}")
    return result


def _section_geometry(route_geometry: dict, begin: float, end: float, county):
    parts = _measure_intervals(route_geometry["paths"], begin, end)
    clipped = [part.intersection(county) for part in parts]
    clipped = [part for part in clipped if not part.is_empty and part.length > 0]
    return unary_union(clipped) if clipped else None


def _match_model_metric(section, roads: gpd.GeoDataFrame, tolerance_m: int, metric: str):
    corridor = section.buffer(tolerance_m, cap_style=2)
    positions = sorted(roads.sindex.query(corridor, predicate="intersects"))
    values = []
    weights = []
    for position in positions:
        road = roads.geometry.iloc[int(position)]
        overlap_length = road.intersection(corridor).length
        if overlap_length > 0:
            values.append(float(roads[metric].iloc[int(position)]))
            weights.append(overlap_length)
    if not weights:
        return None, 0
    return float(np.average(values, weights=weights)), len(weights)


def _match_baseline_volume(section, roads: gpd.GeoDataFrame, tolerance_m: int):
    return _match_model_metric(section, roads, tolerance_m, "baseline_volume")


def _write_validation_plots(sections: gpd.GeoDataFrame, output_dir: Path) -> list[dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    plots = []
    for metric, title in (
        ("model_baseline_workers", "AADT vs. modeled baseline volume"),
        ("model_added_person_minutes", "AADT vs. modeled added person-minutes"),
        ("model_stranded_workers", "AADT vs. modeled stranded workers"),
    ):
        figure, axes = plt.subplots(1, 3, figsize=(15, 4.5), sharex=True)
        for axis, tolerance in zip(axes, TOLERANCES_M):
            model_column = f"{metric}_{tolerance}m"
            matched = sections[
                ["aadt_vehicles_per_day", model_column]
            ].dropna()
            axis.scatter(
                matched["aadt_vehicles_per_day"],
                matched[model_column],
                s=12,
                alpha=0.55,
            )
            axis.set_title(f"{tolerance} m match")
            axis.set_xlabel("AADT vehicles/day")
            axis.set_ylabel(metric.replace("_", " ").replace("model ", ""))
            axis.grid(alpha=0.2)
        figure.suptitle(title)
        figure.tight_layout()
        path = output_dir / f"{metric}.png"
        figure.savefig(path, dpi=160, bbox_inches="tight")
        plt.close(figure)
        plots.append({
            "title": title,
            "path": str(path.relative_to(ROOT)),
            "sha256": _sha256(path),
        })
    return plots


def _build_spot_check_table(sections: gpd.GeoDataFrame, count: int = 20) -> pd.DataFrame:
    spot_check = sections[
        [
            "station",
            "route_id",
            "route_snapshot_description",
            "begin_milepoint",
            "end_milepoint",
            "description",
            "aadt_vehicles_per_day",
            "model_baseline_workers_30m",
            "model_added_person_minutes_30m",
            "model_stranded_workers_30m",
            "matched_osm_segments_30m",
        ]
    ].copy()
    spot_check["aadt_rank"] = spot_check["aadt_vehicles_per_day"].rank(
        method="average", ascending=False
    )
    spot_check["baseline_volume_rank"] = spot_check[
        "model_baseline_workers_30m"
    ].rank(method="average", ascending=False)
    spot_check["absolute_baseline_rank_gap"] = (
        spot_check["aadt_rank"] - spot_check["baseline_volume_rank"]
    ).abs()
    return (
        spot_check.sort_values(
            ["absolute_baseline_rank_gap", "route_id", "station"],
            ascending=[False, True, True],
        )
        .head(count)
        .copy()
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_aadt(config_path: Path) -> None:
    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    paths = config["paths"]
    aadt_year = int(config["aadt_year"])
    inputs = {
        key: ROOT / paths[key]
        for key in ("aadt", "aadt_routes", "aadt_boundary", "criticality", "geometry")
    }
    for path in inputs.values():
        if not path.exists():
            raise FileNotFoundError(f"Required AADT validation input does not exist: {path}")

    sheet = f"UnroundedAADT{aadt_year}"
    aadt = pd.read_excel(inputs["aadt"], sheet_name=sheet, dtype={"STATION": str, "RouteID": str})
    aadt_column = f"AADT{aadt_year}"
    required = {"STATION", "RouteID", "BeginPoint", "EndPoint", "Section_Length", "DESC", aadt_column}
    if not required.issubset(aadt.columns):
        raise ValueError(f"AADT worksheet is missing fields: {sorted(required-set(aadt.columns))}")
    if aadt[["RouteID", "BeginPoint", "EndPoint"]].duplicated().any():
        raise ValueError("AADT worksheet contains duplicate route and milepoint intervals")
    aadt[aadt_column] = pd.to_numeric(aadt[aadt_column], errors="raise")

    routes = _read_route_features(inputs["aadt_routes"])
    county = gpd.read_file(inputs["aadt_boundary"]).to_crs("EPSG:26912").geometry.union_all()

    route_rows = []
    measure_failures = []
    for row in aadt.itertuples(index=False):
        route_id = str(row.RouteID)
        route = routes.get(route_id)
        if route is None:
            continue
        try:
            section = _section_geometry(
                route["geometry"], row.BeginPoint, row.EndPoint, county
            )
        except ValueError as exc:
            measure_failures.append({
                "station": "" if pd.isna(row.STATION) else str(row.STATION),
                "route_id": route_id,
                "reason": str(exc),
            })
            continue
        if section is None:
            continue
        route_rows.append({
            "station": "" if pd.isna(row.STATION) else str(row.STATION),
            "route_id": route_id,
            "route_snapshot_description": route["description"],
            "begin_milepoint": float(row.BeginPoint),
            "end_milepoint": float(row.EndPoint),
            "section_length_miles": float(row.Section_Length),
            "description": "" if pd.isna(row.DESC) else str(row.DESC),
            "aadt_vehicles_per_day": float(getattr(row, aadt_column)),
            "geometry": section,
        })

    sections = gpd.GeoDataFrame(route_rows, geometry="geometry", crs="EPSG:26912")
    roads = gpd.read_file(inputs["geometry"]).to_crs("EPSG:26912")
    metrics = pd.read_csv(inputs["criticality"], dtype={"seg_id": str})
    if "seg_id" not in roads or roads["seg_id"].duplicated().any():
        raise ValueError("OSM geometry must contain unique seg_id values")
    if metrics["seg_id"].duplicated().any():
        raise ValueError("Criticality table contains duplicate seg_id values")
    if set(roads.seg_id.astype(str)) != set(metrics.seg_id.astype(str)):
        raise ValueError("Criticality and GeoJSON segment IDs do not match exactly")
    roads["seg_id"] = roads["seg_id"].astype(str)
    metrics["seg_id"] = metrics["seg_id"].astype(str)
    required_metrics = ["baseline_volume", "added_person_minutes", "stranded_workers"]
    missing_metrics = sorted(set(required_metrics).difference(metrics.columns))
    if missing_metrics:
        raise ValueError(f"Criticality table is missing metrics: {missing_metrics}")
    roads = roads.merge(
        metrics[["seg_id", *required_metrics]],
        on="seg_id",
        how="left",
        validate="one_to_one",
    )
    for metric in required_metrics:
        roads[metric] = pd.to_numeric(roads[metric], errors="raise")
        if roads[metric].isna().any():
            raise ValueError(f"Criticality metric contains missing values: {metric}")

    for tolerance in TOLERANCES_M:
        scores = []
        counts = []
        for section in sections.geometry:
            score, count = _match_baseline_volume(section, roads, tolerance)
            scores.append(score)
            counts.append(count)
        sections[f"model_baseline_workers_{tolerance}m"] = scores
        sections[f"matched_osm_segments_{tolerance}m"] = counts
        for metric in ("added_person_minutes", "stranded_workers"):
            metric_scores = []
            for section in sections.geometry:
                score, _ = _match_model_metric(section, roads, tolerance, metric)
                metric_scores.append(score)
            sections[f"model_{metric}_{tolerance}m"] = metric_scores

    output_path = ROOT / paths["aadt_validation"]
    summary_path = ROOT / paths["aadt_validation_summary"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    output_columns = [
        "station", "route_id", "begin_milepoint", "end_milepoint",
        "route_snapshot_description", "section_length_miles", "description",
        "aadt_vehicles_per_day",
    ]
    for tolerance in TOLERANCES_M:
        output_columns.extend((
            f"model_baseline_workers_{tolerance}m",
            f"matched_osm_segments_{tolerance}m",
            f"model_added_person_minutes_{tolerance}m",
            f"model_stranded_workers_{tolerance}m",
        ))
    sections[output_columns].sort_values(["route_id", "station"]).to_csv(output_path, index=False)

    validation_plot_dir = ROOT / "data" / "processed" / "aadt_validation"
    validation_plots = _write_validation_plots(sections, validation_plot_dir)
    spot_check = _build_spot_check_table(sections)
    spot_check_path = ROOT / "data" / "processed" / "aadt_validation_spot_check.csv"
    spot_check.to_csv(spot_check_path, index=False)

    correlations = {}
    for tolerance in TOLERANCES_M:
        model_column = f"model_baseline_workers_{tolerance}m"
        matched = sections[["aadt_vehicles_per_day", model_column]].dropna()
        if len(matched) >= 3 and matched["aadt_vehicles_per_day"].nunique() > 1 and matched[model_column].nunique() > 1:
            result = spearmanr(matched["aadt_vehicles_per_day"], matched[model_column])
            rho = float(result.statistic)
            p_value = float(result.pvalue)
        else:
            rho = None
            p_value = None
        criticality_correlations = {}
        for metric in ("added_person_minutes", "stranded_workers"):
            criticality_column = f"model_{metric}_{tolerance}m"
            criticality_matched = sections[["aadt_vehicles_per_day", criticality_column]].dropna()
            if (
                len(criticality_matched) >= 3
                and criticality_matched["aadt_vehicles_per_day"].nunique() > 1
                and criticality_matched[criticality_column].nunique() > 1
            ):
                criticality_result = spearmanr(
                    criticality_matched["aadt_vehicles_per_day"],
                    criticality_matched[criticality_column],
                )
                criticality_correlations[metric] = {
                    "matched_station_sections": int(len(criticality_matched)),
                    "spearman_rho": float(criticality_result.statistic),
                    "p_value": float(criticality_result.pvalue),
                }
            else:
                criticality_correlations[metric] = {
                    "matched_station_sections": int(len(criticality_matched)),
                    "spearman_rho": None,
                    "p_value": None,
                }
        correlations[str(tolerance)] = {
            "matched_station_sections": int(len(matched)),
            "eligible_station_sections": int(len(sections)),
            "spearman_rho": rho,
            "p_value": p_value,
            "criticality_vs_aadt": criticality_correlations,
        }

    summary = {
        "status": "provisional",
        "aadt_year": aadt_year,
        "aadt_sheet": sheet,
        "aadt_rows_in_workbook": int(len(aadt)),
        "station_sections_intersecting_county": int(len(sections)),
        "route_measure_failures": measure_failures,
        "matching_method": (
            "Interpolate UDOT route M-values between each station's begin/end milepoints, "
            "clip the section to the saved county boundary, buffer by the listed tolerance, "
            "and calculate the overlap-length-weighted mean baseline_volume of intersecting "
            "OSM segments. The same spatial match also aggregates added_person_minutes and "
            "stranded_workers for a provisional criticality-versus-AADT rank comparison."
        ),
        "correlations_by_tolerance_m": correlations,
        "validation_plots": validation_plots,
        "manual_review_candidates": {
            "path": str(spot_check_path.relative_to(ROOT)),
            "sha256": _sha256(spot_check_path),
            "count": int(len(spot_check)),
            "selection": "Largest absolute rank gaps between AADT and modeled baseline volume at the 30 m match tolerance.",
            "status": "candidate sections only; no hand verification performed",
        },
        "data_sources": {
            "aadt_workbook": {
                "path": str(inputs["aadt"].relative_to(ROOT)),
                "sheet": sheet,
                "source": "https://drive.google.com/drive/folders/12viSRNxzX25uKvS2I1tO0m9-42dRkTZo",
                "sha256": _sha256(inputs["aadt"]),
            },
            "route_measure_snapshot": {
                "path": str(inputs["aadt_routes"].relative_to(ROOT)),
                "source": "https://services.arcgis.com/pA2nEVnB6tquxgOW/arcgis/rest/services/UDOT_Routes_ALRS/FeatureServer/0",
                "sha256": _sha256(inputs["aadt_routes"]),
            },
            "county_boundary": {
                "path": str(inputs["aadt_boundary"].relative_to(ROOT)),
                "source": "OpenStreetMap geocoder snapshot, 2026-11-20",
                "sha256": _sha256(inputs["aadt_boundary"]),
            },
            "model_criticality": {
                "path": str(inputs["criticality"].relative_to(ROOT)),
                "sha256": _sha256(inputs["criticality"]),
            },
            "model_geometry": {
                "path": str(inputs["geometry"].relative_to(ROOT)),
                "sha256": _sha256(inputs["geometry"]),
            },
        },
        "limitations": [
            "AADT is vehicles per day; modeled baseline_volume is workers using a segment on a typical weekday. Only rank correlation is interpreted, not magnitude agreement.",
            "Criticality-versus-AADT correlations aggregate segment criticality within route sections with overlap-length-weighted averages; this spatial aggregation is not segment-level validation.",
            "The route-measure service snapshot and OSM network are from different dates.",
            "Current OSM network provenance has a documented mixed-endpoint cache caveat; a clean endpoint-isolated rebuild has not completed.",
            "Spatial route matching is approximate and its tolerance affects which OSM segments are included.",
            "This is a screening comparison, not independent validation of closure criticality or causal effects.",
        ],
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"Provisional AADT comparison: {len(sections):,} station sections; "
        f"Spearman rho at 15/30/50 m = "
        f"{correlations['15']['spearman_rho']}, "
        f"{correlations['30']['spearman_rho']}, "
        f"{correlations['50']['spearman_rho']}"
    )
    print(f"Results: {output_path}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    args = parser.parse_args()
    validate_aadt(args.config)
