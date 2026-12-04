import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "12_refresh_network.py"
SPEC = importlib.util.spec_from_file_location("refresh_network", MODULE_PATH)
REFRESH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REFRESH)


class RefreshNetworkTests(unittest.TestCase):
    def test_validate_stage_rejects_missing_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(RuntimeError, "missing"):
                REFRESH.validate_stage(Path(temp_dir))
