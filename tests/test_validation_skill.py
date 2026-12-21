import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = (
    Path(__file__).resolve().parents[1]
    / ".agents/skills/financial-reconciliation-validation"
)


class ValidationTests(unittest.TestCase):
    def test_resume_in_clean_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:

            def run(script):
                return subprocess.run(
                    [sys.executable, str(SKILL / "scripts" / (script + ".py"))],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )

            self.assertNotEqual(run("verify_handoff").returncode, 0)
            root = Path(tmp) / ".local-notes/financial-reconciliation"
            root.mkdir(parents=True)
            state = dict(
                card="SAMPLE",
                system="test",
                instrument="Test",
                cycles={"First": "2025-01-31"},
                files={},
            )
            for doc in ("SESSION_HANDOFF", "GITHUB_TRACKING", "PENDING_WORK"):
                (root / (doc + ".md")).write_text("SAMPLE")
            cells = {
                k: {"effective": v}
                for k, v in zip("CDEG", ("ARS", "-10.25", "Test", "First"))
            }

            def charge(name, amount):
                return json.dumps(
                    dict(
                        source=dict(system="test"),
                        references=dict(statement_close="2025-01-31"),
                        parsed=dict(currency="ARS", description=name, amount=amount),
                    )
                )

            files = dict(
                snapshot=json.dumps(dict(rows=[dict(row=3, cells=cells)])),
                relations="[]",
                free="[4]",
                movements="\n".join(
                    [
                        charge("Shop", "12.30"),
                        charge("Refund", "-2.05"),
                        charge("SU PAGO", "-10"),
                    ]
                ),
            )
            for key, value in files.items():
                (root / key).write_text(value)
                state["files"][key] = dict(
                    path=key, sha256=hashlib.sha256(value.encode()).hexdigest()
                )
            (root / "state.json").write_text(json.dumps(state))
            self.assertEqual(run("verify_handoff").returncode, 0)
            self.assertIn("3 observations", run("inspect_state").stdout)
            self.assertIn("First | 10.25 | 10.25 | 0.00", run("compare_totals").stdout)
            (root / "snapshot").write_text("{}")
            self.assertIn("Stale snapshot", run("verify_handoff").stderr)
