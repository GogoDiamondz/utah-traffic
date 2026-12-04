import importlib.util
from pathlib import Path
import unittest

import networkx as nx
import pandas as pd


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "07_gateway_sensitivity.py"
SPEC = importlib.util.spec_from_file_location("gateway_sensitivity", MODULE_PATH)
SENSITIVITY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SENSITIVITY)


class GatewaySensitivityTests(unittest.TestCase):
    def test_crossing_representatives_keep_their_parent_gateway_node(self):
        graph = nx.MultiDiGraph()
        graph.add_node(10, x=100.0, y=200.0)
        graph.add_node(11, x=300.0, y=400.0)
        gateways = [{
            "gateway_id": 1,
            "node": 1000,
            "x": 200.0,
            "y": 300.0,
            "members": [10, 11],
        }]

        representatives = SENSITIVITY._nearest_crossing_gateways(gateways, graph)

        self.assertEqual(len(representatives), 2)
        self.assertEqual([item["node"] for item in representatives], [1000, 1000])
        self.assertEqual(
            [(item["x"], item["y"]) for item in representatives],
            [(100.0, 200.0), (300.0, 400.0)],
        )

    def test_assignment_summary_counts_affected_pairs_without_double_counting(self):
        demand = pd.DataFrame({
            "home_tract": ["H1", "H2", "H1"],
            "work_tract": ["W1", "W2", "W2"],
            "workers": [10, 20, 5],
        })
        reference = {
            "home": {"H1": 1, "H2": 2},
            "work": {"W1": 3, "W2": 4},
        }
        alternative = {
            "home": {"H1": 5, "H2": 2},
            "work": {"W1": 3, "W2": 9},
        }

        summary = SENSITIVITY._assignment_change_summary(
            demand,
            reference,
            alternative,
        )

        self.assertEqual(summary["changed_home_tracts"], 1)
        self.assertEqual(summary["changed_work_tracts"], 1)
        self.assertEqual(summary["affected_od_pairs"], 3)
        self.assertEqual(summary["affected_workers"], 35)


if __name__ == "__main__":
    unittest.main()
