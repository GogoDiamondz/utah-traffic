import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "10_build_manifest.py"
SPEC = importlib.util.spec_from_file_location("reproducibility_manifest", MODULE_PATH)
MANIFEST = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MANIFEST)


class ReproducibilityManifestTests(unittest.TestCase):
    def test_check_manifest_accepts_matching_artifact(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            artifact = root / "artifact.txt"
            artifact.write_text("unchanged", encoding="utf-8")
            manifest_path = root / "manifest.json"
            manifest_path.write_text(
                '{"artifacts": [{"path": "artifact.txt", "sha256": "'
                + MANIFEST._sha256(artifact)
                + '"}]}',
                encoding="utf-8",
            )
            original_root = MANIFEST.ROOT
            MANIFEST.ROOT = root
            try:
                self.assertTrue(MANIFEST.check_manifest(manifest_path))
            finally:
                MANIFEST.ROOT = original_root

    def test_check_manifest_detects_changed_artifact(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            artifact = root / "artifact.txt"
            artifact.write_text("changed", encoding="utf-8")
            manifest_path = root / "manifest.json"
            manifest_path.write_text(
                '{"artifacts": [{"path": "artifact.txt", "sha256": "old"}]}',
                encoding="utf-8",
            )
            original_root = MANIFEST.ROOT
            MANIFEST.ROOT = root
            try:
                self.assertFalse(MANIFEST.check_manifest(manifest_path))
            finally:
                MANIFEST.ROOT = original_root
