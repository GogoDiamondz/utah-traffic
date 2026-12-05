import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "12_refresh_network.py"
SPEC = importlib.util.spec_from_file_location("refresh_network", MODULE_PATH)
REFRESH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REFRESH)


class RefreshNetworkTests(unittest.TestCase):
    def test_validate_stage_rejects_missing_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(RuntimeError, "missing"):
                REFRESH.validate_stage(Path(temp_dir))

    def test_promotion_failure_restores_live_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            stage = root / "stage"
            stage.mkdir()
            targets = {
                name: root / relative
                for name, relative in REFRESH.PROMOTION_TARGETS.items()
            }
            for index, (name, target) in enumerate(targets.items()):
                staged_file = stage / name
                staged_file.parent.mkdir(parents=True, exist_ok=True)
                staged_file.write_text(f"staged-{name}", encoding="utf-8")
                if index:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(f"live-{name}", encoding="utf-8")

            failed_target = list(targets.values())[1]
            original_replace = Path.replace
            injected_failure = False

            def fail_one_promotion(source, destination):
                nonlocal injected_failure
                destination = Path(destination)
                if (
                    destination == failed_target
                    and source.name.endswith(".refreshing")
                    and not injected_failure
                ):
                    injected_failure = True
                    raise OSError("simulated promotion failure")
                return original_replace(source, destination)

            with patch.object(REFRESH, "ROOT", root):
                with patch.object(Path, "replace", fail_one_promotion):
                    with self.assertRaisesRegex(
                        RuntimeError,
                        "all replaced live artifacts were restored",
                    ):
                        REFRESH.promote_stage(stage)

            self.assertFalse(next(iter(targets.values())).exists())
            for name, target in list(targets.items())[1:]:
                self.assertEqual(target.read_text(encoding="utf-8"), f"live-{name}")
