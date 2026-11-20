import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import networkx as nx
from shapely.geometry import LineString


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "02_build_network.py"
SPEC = importlib.util.spec_from_file_location("network_stage", MODULE_PATH)
NETWORK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NETWORK)


class NetworkGeometryTests(unittest.TestCase):
    def test_geojson_has_one_stable_feature_for_reciprocal_edges(self):
        graph = nx.MultiDiGraph()
        graph.graph["crs"] = "EPSG:26912"
        graph.add_node(1, x=500000, y=4400000)
        graph.add_node(2, x=500100, y=4400000)
        attributes = {
            "seg_id": "1:2:0",
            "name": "Test Road",
            "highway": "primary",
            "near_boundary": False,
            "geometry": LineString([(500000, 4400000), (500100, 4400000)]),
        }
        graph.add_edge(1, 2, key=0, **attributes)
        graph.add_edge(2, 1, key=0, **attributes)

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "edge_geometry.geojson"
            count = NETWORK._write_segment_geojson(graph, output, "EPSG:26912")
            geojson = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(count, 1)
        self.assertEqual(geojson["type"], "FeatureCollection")
        self.assertEqual(geojson["features"][0]["properties"]["seg_id"], "1:2:0")
        self.assertEqual(geojson["features"][0]["properties"]["name"], "Test Road")
        self.assertEqual(geojson["features"][0]["geometry"]["type"], "LineString")


if __name__ == "__main__":
    unittest.main()
