import hashlib
import importlib.util
from pathlib import Path
import unittest

import networkx as nx


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "09_tie_sensitivity.py"
SPEC = importlib.util.spec_from_file_location("tie_sensitivity", MODULE_PATH)
SENSITIVITY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SENSITIVITY)


class TieSensitivityTests(unittest.TestCase):
    def test_perturbation_is_deterministic_and_leaves_connectors_unchanged(self):
        graph = nx.MultiDiGraph()
        for start, end in ((1, 2), (2, 1)):
            graph.add_edge(
                start,
                end,
                key=0,
                seg_id="road-segment",
                travel_time=10.0,
                routing_weight=10.01,
            )
        graph.add_edge(
            2,
            3,
            key=0,
            is_gateway_connector=True,
            travel_time=0.0,
            routing_weight=0.0,
        )

        changed = SENSITIVITY._apply_tie_perturbation(graph, 0.1)

        digest = hashlib.sha256(b"road-segment").digest()
        tie_break = int.from_bytes(digest[:8], "big") / (2**64 - 1)
        expected_weight = 10.0 + 0.1 * tie_break
        self.assertEqual(changed, {"road-segment"})
        self.assertAlmostEqual(graph[1][2][0]["routing_weight"], expected_weight)
        self.assertAlmostEqual(graph[2][1][0]["routing_weight"], expected_weight)
        self.assertEqual(graph[2][3][0]["routing_weight"], 0.0)

    def test_perturbation_rejects_negative_or_nonfinite_values(self):
        graph = nx.MultiDiGraph()
        for value in (-0.1, float("inf")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "nonnegative finite"):
                    SENSITIVITY._apply_tie_perturbation(graph, value)


if __name__ == "__main__":
    unittest.main()
