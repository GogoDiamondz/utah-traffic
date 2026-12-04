import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "run_project.py"
SPEC = importlib.util.spec_from_file_location("run_project", MODULE_PATH)
RUN_PROJECT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN_PROJECT)


class RunProjectTests(unittest.TestCase):
    def test_run_app_builds_streamlit_command(self):
        with patch.object(RUN_PROJECT, "run", return_value=0) as runner:
            self.assertEqual(RUN_PROJECT.run_app(), 0)
        command = runner.call_args.args[0]
        self.assertIn("streamlit", command)
        self.assertIn("app.py", command)

    def test_run_checks_requires_existing_manifest(self):
        original_manifest = RUN_PROJECT.ROOT / "data" / "processed" / "reproducibility_manifest.json"
        if original_manifest.exists():
            with patch.object(RUN_PROJECT, "run", return_value=0) as runner:
                self.assertEqual(RUN_PROJECT.run_checks(), 0)
                self.assertEqual(runner.call_count, 4)
