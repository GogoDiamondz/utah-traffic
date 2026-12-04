import importlib.util
from pathlib import Path
import unittest

from shapely.geometry import LineString


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "05_validate_aadt.py"
SPEC = importlib.util.spec_from_file_location("aadt_validation", MODULE_PATH)
VALIDATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATION)


class AADTValidationTests(unittest.TestCase):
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
