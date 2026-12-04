import importlib.util
from pathlib import Path
import unittest

import networkx as nx


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "02_build_network.py"
SPEC = importlib.util.spec_from_file_location("network_stage", MODULE_PATH)
NETWORK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NETWORK)


class GatewayGroupingTests(unittest.TestCase):
    def test_grouping_uses_transitive_distance_clusters_in_stable_order(self):
        graph = nx.MultiDiGraph()
        graph.add_node(40, x=100.0, y=0.0)
        graph.add_node(30, x=18.0, y=0.0)
        graph.add_node(20, x=9.0, y=0.0)
        graph.add_node(10, x=0.0, y=0.0)

        groups = NETWORK._cluster_gateway_crossings(
            graph,
            [10, 20, 30, 40],
            10.0,
        )

        self.assertEqual(groups, [[10, 20, 30], [40]])

    def test_grouping_rejects_nonpositive_or_nonfinite_radius(self):
        graph = nx.MultiDiGraph()
        graph.add_node(1, x=0.0, y=0.0)

        for radius in (0.0, -1.0, float("nan")):
            with self.subTest(radius=radius):
                with self.assertRaisesRegex(ValueError, "positive and finite"):
                    NETWORK._cluster_gateway_crossings(graph, [1], radius)


if __name__ == "__main__":
    unittest.main()
