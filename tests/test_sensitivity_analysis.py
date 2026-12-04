import importlib.util
from pathlib import Path
import unittest

import networkx as nx
import pandas as pd


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "06_sensitivity_analysis.py"
SPEC = importlib.util.spec_from_file_location("sensitivity_analysis", MODULE_PATH)
SENSITIVITY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SENSITIVITY)


class SpeedSensitivityTests(unittest.TestCase):
    def test_speed_multiplier_changes_selected_classes_only(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(
            1,
            2,
            key=0,
            seg_id="secondary-road",
            highway="secondary",
            travel_time=60.0,
            routing_weight=60.005,
            speed_kph=40.0,
        )
        graph.add_edge(
            2,
            3,
            key=0,
            seg_id="primary-road",
            highway="primary",
            travel_time=30.0,
            routing_weight=30.005,
            speed_kph=60.0,
        )
        graph.add_edge(
            3,
            4,
            key=0,
            highway="gateway_connector",
            travel_time=0.0,
            routing_weight=0.0,
            is_gateway_connector=True,
        )

        changed = SENSITIVITY._apply_speed_multiplier(graph, 0.8, 0.01)

        self.assertEqual(changed, {"secondary-road"})
        self.assertAlmostEqual(graph[1][2][0]["travel_time"], 75.0)
        self.assertAlmostEqual(graph[1][2][0]["speed_kph"], 32.0)
        self.assertEqual(graph[2][3][0]["travel_time"], 30.0)
        self.assertEqual(graph[3][4][0]["travel_time"], 0.0)

    def test_speed_multiplier_rejects_nonpositive_values(self):
        graph = nx.MultiDiGraph()
        with self.assertRaisesRegex(ValueError, "positive finite"):
            SENSITIVITY._apply_speed_multiplier(graph, 0, 0.01)

    def test_rank_comparison_reports_top_group_changes(self):
        reference = pd.DataFrame({
            "seg_id": [f"segment-{index:02}" for index in range(30)],
            "added_person_minutes": list(range(30, 0, -1)),
        })
        scenario = reference.copy()
        scenario.loc[scenario.seg_id.eq("segment-00"), "added_person_minutes"] = 5
        scenario.loc[scenario.seg_id.eq("segment-25"), "added_person_minutes"] = 31

        comparison = SENSITIVITY._rank_comparison(
            reference,
            scenario,
            "added_person_minutes",
        )

        self.assertEqual(comparison["top_20_overlap_count"], 19)
        self.assertAlmostEqual(comparison["top_20_jaccard"], 19 / 21)
        self.assertEqual(comparison["top_25_overlap_count"], 24)
        self.assertAlmostEqual(comparison["top_25_jaccard"], 24 / 26)
        self.assertLess(comparison["spearman_rank_correlation"], 1.0)


if __name__ == "__main__":
    unittest.main()
