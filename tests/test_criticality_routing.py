import importlib.util
from pathlib import Path
import tempfile
import unittest

import networkx as nx
import numpy as np
from scipy.sparse.csgraph import dijkstra


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "04_build_criticality.py"
SPEC = importlib.util.spec_from_file_location("criticality_stage", MODULE_PATH)
CRITICALITY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CRITICALITY)


def _road(graph, start, end, seg_id, seconds, key=0, routing_weight=None):
    graph.add_edge(
        start,
        end,
        key=key,
        seg_id=seg_id,
        travel_time=seconds,
        routing_weight=seconds if routing_weight is None else routing_weight,
        name=seg_id,
        highway="primary",
        near_boundary=False,
    )


def _sweep(graph, start, end, checkpoint_path, journeys=None):
    (
        _,
        node_index,
        matrix,
        best,
        closure_arcs,
        metadata,
    ) = CRITICALITY._build_routing_graph(graph)
    journeys = journeys or [(start, end)]
    demand = [
        {
            "home": str(origin),
            "work": str(destination),
            "origin": node_index[origin],
            "destination": node_index[destination],
            "workers": 100.0,
        }
        for origin, destination in journeys
    ]
    affected = CRITICALITY._baseline_routes(demand, matrix, best, metadata)
    return CRITICALITY._run_closures(
        sorted(metadata),
        affected,
        matrix,
        best,
        closure_arcs,
        metadata,
        checkpoint_path,
        "test",
        25,
    )


class CriticalityRoutingTests(unittest.TestCase):
    def test_closure_reroutes_and_scores_added_person_minutes(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "fast-1", 1)
        _road(graph, 2, 4, "fast-2", 1)
        _road(graph, 1, 3, "alt-1", 3)
        _road(graph, 3, 4, "alt-2", 3)

        with tempfile.TemporaryDirectory() as temp_dir:
            results = _sweep(graph, 1, 4, Path(temp_dir) / "checkpoint.csv")

        self.assertAlmostEqual(results["fast-1"]["baseline_volume"], 100)
        self.assertAlmostEqual(results["fast-1"]["added_person_minutes"], 100 * 4 / 60)
        self.assertEqual(results["fast-1"]["stranded_workers"], 0)
        self.assertAlmostEqual(results["alt-1"]["baseline_volume"], 0)
        self.assertAlmostEqual(results["alt-1"]["added_person_minutes"], 0)

    def test_tie_break_weight_does_not_contribute_to_reported_delay(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "baseline", 10, routing_weight=12)
        _road(graph, 1, 3, "alternate-1", 7.5, routing_weight=8)
        _road(graph, 3, 2, "alternate-2", 7.5, routing_weight=8)

        with tempfile.TemporaryDirectory() as temp_dir:
            results = _sweep(graph, 1, 2, Path(temp_dir) / "checkpoint.csv")

        self.assertAlmostEqual(
            results["baseline"]["added_person_minutes"],
            100 * 5 / 60,
        )

    def test_closure_counts_unreachable_workers_as_stranded(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "only-road", 30)

        with tempfile.TemporaryDirectory() as temp_dir:
            results = _sweep(graph, 1, 2, Path(temp_dir) / "checkpoint.csv")

        self.assertEqual(results["only-road"]["stranded_workers"], 100)
        self.assertAlmostEqual(results["only-road"]["added_person_minutes"], 0)

    def test_closure_removes_both_directions_of_a_segment(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "bidirectional-road", 30)
        _road(graph, 2, 1, "bidirectional-road", 30)

        with tempfile.TemporaryDirectory() as temp_dir:
            results = _sweep(
                graph,
                1,
                2,
                Path(temp_dir) / "checkpoint.csv",
                journeys=[(1, 2), (2, 1)],
            )

        self.assertEqual(results["bidirectional-road"]["baseline_volume"], 200)
        self.assertEqual(results["bidirectional-road"]["stranded_workers"], 200)

    def test_unused_dead_end_has_zero_closure_impact(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "commute-road", 30)
        _road(graph, 3, 4, "unused-dead-end", 20)

        with tempfile.TemporaryDirectory() as temp_dir:
            results = _sweep(graph, 1, 2, Path(temp_dir) / "checkpoint.csv")

        self.assertEqual(results["unused-dead-end"]["baseline_volume"], 0)
        self.assertEqual(results["unused-dead-end"]["added_person_minutes"], 0)
        self.assertEqual(results["unused-dead-end"]["stranded_workers"], 0)

    def test_parallel_similar_speed_segment_has_small_closure_impact(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "parallel-fast", 30, key=0)
        _road(graph, 1, 2, "parallel-similar", 30.5, key=1)

        with tempfile.TemporaryDirectory() as temp_dir:
            results = _sweep(graph, 1, 2, Path(temp_dir) / "checkpoint.csv")

        self.assertAlmostEqual(
            results["parallel-fast"]["added_person_minutes"],
            100 * 0.5 / 60,
        )
        self.assertEqual(results["parallel-fast"]["stranded_workers"], 0)

    def test_closures_never_report_negative_added_person_minutes(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "fast-1", 1)
        _road(graph, 2, 4, "fast-2", 1)
        _road(graph, 1, 3, "alt-1", 3)
        _road(graph, 3, 4, "alt-2", 3)

        with tempfile.TemporaryDirectory() as temp_dir:
            results = _sweep(graph, 1, 4, Path(temp_dir) / "checkpoint.csv")

        self.assertTrue(
            all(row["added_person_minutes"] >= 0 for row in results.values())
        )

    def test_closure_sweep_preserves_no_closure_baseline_distances(self):
        graph = nx.MultiDiGraph()
        _road(graph, 1, 2, "fast-1", 1)
        _road(graph, 2, 4, "fast-2", 1)
        _road(graph, 1, 3, "alt-1", 3)
        _road(graph, 3, 4, "alt-2", 3)
        (
            _,
            node_index,
            matrix,
            best,
            closure_arcs,
            metadata,
        ) = CRITICALITY._build_routing_graph(graph)
        origins = np.asarray([node_index[1]], dtype=np.int32)
        baseline_distances = dijkstra(matrix, directed=True, indices=origins)
        original_weights = matrix.data.copy()
        demand = [
            {
                "home": "1",
                "work": "4",
                "origin": node_index[1],
                "destination": node_index[4],
                "workers": 100.0,
            }
        ]
        affected = CRITICALITY._baseline_routes(demand, matrix, best, metadata)

        with tempfile.TemporaryDirectory() as temp_dir:
            CRITICALITY._run_closures(
                sorted(metadata),
                affected,
                matrix,
                best,
                closure_arcs,
                metadata,
                Path(temp_dir) / "checkpoint.csv",
                "test",
                25,
            )

        np.testing.assert_array_equal(matrix.data, original_weights)
        np.testing.assert_array_equal(
            dijkstra(matrix, directed=True, indices=origins),
            baseline_distances,
        )


if __name__ == "__main__":
    unittest.main()
