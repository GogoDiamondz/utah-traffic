import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "11_build_ai_evidence.py"
SPEC = importlib.util.spec_from_file_location("ai_evidence", MODULE_PATH)
AI_EVIDENCE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AI_EVIDENCE)


class AIEvidenceTests(unittest.TestCase):
    def test_generated_evidence_passes_integrity_check(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "bounded_ai.json"
            AI_EVIDENCE.build_evidence(output)
            self.assertTrue(AI_EVIDENCE.check_evidence(output))

    def test_changed_evidence_fails_integrity_check(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "bounded_ai.json"
            AI_EVIDENCE.build_evidence(output)
            data = AI_EVIDENCE.json.loads(output.read_text(encoding="utf-8"))
            data["status"] = "changed"
            output.write_text(AI_EVIDENCE.json.dumps(data, indent=2), encoding="utf-8")
            self.assertFalse(AI_EVIDENCE.check_evidence(output))
