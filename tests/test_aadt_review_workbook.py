import importlib.util
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "13_build_aadt_review_workbook.py"
SPEC = importlib.util.spec_from_file_location("aadt_review_workbook", MODULE_PATH)
WORKBOOK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WORKBOOK)


class AADTReviewWorkbookTests(unittest.TestCase):
    def test_workbook_includes_source_comparison_map_link_and_review_fields(self):
        candidate = {column: None for column in WORKBOOK.CANDIDATE_COLUMNS}
        candidate.update({
            "Station ID": "035-3430",
            "AADT Route ID": "0085PM",
            "UDOT route snapshot description": "Mountain View Corridor",
            "Open OSM map": "https://www.openstreetmap.org/?mlat=40&mlon=-111",
        })
        osm_match = {column: None for column in WORKBOOK.OSM_COLUMNS}
        osm_match.update({
            "Station ID": "035-3430",
            "OSM road name": "Mountain View Corridor",
            "OSM road class": "trunk",
        })

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "review.xlsx"
            WORKBOOK.write_review_workbook(output_path, [candidate], [osm_match])
            workbook = load_workbook(output_path)

        self.assertEqual(
            workbook.sheetnames,
            ["Start Here", "Candidates", "OSM Segment Matches"],
        )
        candidates = workbook["Candidates"]
        headers = [cell.value for cell in candidates[1]]
        self.assertIn("UDOT route snapshot description", headers)
        self.assertIn("Review status", headers)
        map_cell = candidates.cell(2, headers.index("Open OSM map") + 1)
        self.assertEqual(map_cell.hyperlink.target, candidate["Open OSM map"])
        self.assertIsNone(candidates.cell(2, headers.index("Review status") + 1).value)
        self.assertEqual(
            candidates.data_validations.dataValidation[0].formula1,
            '"Plausible,Possible mismatch,Unclear"',
        )
        self.assertEqual(workbook["OSM Segment Matches"].cell(2, 5).value, "Mountain View Corridor")


if __name__ == "__main__":
    unittest.main()
