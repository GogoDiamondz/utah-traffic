import importlib.util
from pathlib import Path
import unittest

import geopandas as gpd
from shapely.geometry import LineString


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "05_validate_aadt.py"
SPEC = importlib.util.spec_from_file_location("aadt_validation", MODULE_PATH)
VALIDATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATION)


class AADTValidationTests(unittest.TestCase):
    def test_spot_check_table_is_deterministic_and_ranked(self):
        sections = gpd.GeoDataFrame(
            {
                "station": ["a", "b", "c"],
                "route_id": ["r1", "r1", "r2"],
                "route_snapshot_description": ["Route 1", "Route 1", "Route 2"],
                "begin_milepoint": [0.0, 1.0, 0.0],
                "end_milepoint": [1.0, 2.0, 1.0],
                "description": ["A", "B", "C"],
                "aadt_vehicles_per_day": [100.0, 300.0, 200.0],
                "model_baseline_workers_30m": [50.0, 40.0, 30.0],
                "model_added_person_minutes_30m": [10.0, 20.0, 30.0],
                "model_stranded_workers_30m": [0.0, 1.0, 2.0],
                "matched_osm_segments_30m": [1, 1, 1],
            },
            geometry=[LineString([(0, 0), (1, 0)])] * 3,
            crs="EPSG:26912",
        )

        result = VALIDATION._build_spot_check_table(sections, count=2)

        self.assertEqual(len(result), 2)
        self.assertIn("route_snapshot_description", result.columns)
        self.assertIn("absolute_baseline_rank_gap", result.columns)
        self.assertTrue(
            result["absolute_baseline_rank_gap"].is_monotonic_decreasing
        )

    def test_model_metric_match_is_overlap_weighted(self):
        roads = gpd.GeoDataFrame(
            {
                "baseline_volume": [100.0, 300.0],
                "added_person_minutes": [10.0, 30.0],
                "geometry": [LineString([(0, 0), (10, 0)]), LineString([(10, 0), (20, 0)])],
            },
            crs="EPSG:26912",
        )
        section = LineString([(5, -1), (15, -1)])

        baseline, count = VALIDATION._match_model_metric(
            section, roads, 1, "baseline_volume"
        )
        criticality, criticality_count = VALIDATION._match_model_metric(
            section, roads, 1, "added_person_minutes"
        )

        self.assertAlmostEqual(baseline, 200.0)
        self.assertEqual(count, 2)
        self.assertAlmostEqual(criticality, 20.0)
        self.assertEqual(criticality_count, 2)

    def test_measure_interval_interpolates_station_endpoints(self):
        lines = VALIDATION._measure_intervals(
            [[[0, 0, 0], [10, 0, 1], [20, 0, 2]]],
            0.5,
            1.5,
        )

        self.assertEqual(len(lines), 1)
        self.assertEqual(list(lines[0].coords), [(5, 0), (10, 0), (15, 0)])

    def test_measure_interval_rejects_uncovered_station_range(self):
        with self.assertRaisesRegex(ValueError, "do not cover"):
            VALIDATION._measure_intervals([[[0, 0, 0], [10, 0, 1]]], 0.5, 1.5)

    def test_measure_interval_preserves_decreasing_measure_path(self):
        lines = VALIDATION._measure_intervals(
            [[[20, 0, 2], [10, 0, 1], [0, 0, 0]]],
            0.5,
            1.5,
        )

        self.assertEqual(len(lines), 1)
        self.assertEqual(list(lines[0].coords), [(15, 0), (10, 0), (5, 0)])


if __name__ == "__main__":
    unittest.main()
