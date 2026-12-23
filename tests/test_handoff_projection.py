"""Synthetic checks for generated validation continuity and freshness."""

import hashlib
import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / ".agents/skills/financial-reconciliation-validation/scripts"
)
sys.path.insert(0, str(SCRIPTS))
handoff = importlib.import_module("generate_handoff")


def write(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, sort_keys=True))
    return {"path": path, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}


def row(number, amount):
    return {
        "row": number,
        "cells": {
            "A": {"effective": "2025-01-12", "value_type": "numberValue"},
            "B": {"effective": "Example"},
            "C": {"effective": "ARS"},
            "D": {"effective": amount, "value_type": "numberValue"},
            "E": {"effective": "Card"},
            "G": {"effective": "January"},
            "H": {"effective": "Example"},
        },
    }


class HandoffProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / ".local-notes/financial-reconciliation"
        self.root.mkdir(parents=True)
        self.snapshot = {
            "schema_version": "1.0",
            "sheet_id": "synthetic-sheet",
            "rows": [row(3, "-10.250")],
        }
        self.relations = [
            {"row": 3, "import_key": "charge:observation:known", "allocation": "-10.25"}
        ]
        files = {
            "snapshot": write(self.root, "snapshot.json", self.snapshot),
            "relations": write(self.root, "relations.json", self.relations),
            "free": write(self.root, "free.json", [4]),
        }
        movements = self.root / "run/package/movements.jsonl"
        movements.parent.mkdir(parents=True)
        movements.write_text(
            json.dumps(
                {
                    "source": {"system": "test"},
                    "parsed": {
                        "amount": "12.30",
                        "currency": "ARS",
                        "description": "Example",
                    },
                    "references": {"statement_close": "2025-01-31"},
                }
            )
            + "\n"
        )
        files["movements"] = {
            "path": "run/package/movements.jsonl",
            "sha256": handoff.hash_file(movements),
        }
        self.state = {
            "card": "REC-03",
            "system": "test",
            "instrument": "Card",
            "cycles": {"January": "2025-01-31"},
            "files": files,
        }
        write(self.root, "state.json", self.state)
        manifest = {
            "schema_version": "1.0",
            "movements": {"sha256": files["movements"]["sha256"]},
        }
        write(self.root, "run/package/manifest.json", manifest)
        manifest_digest = handoff.digest(handoff.canonical(manifest))
        result = {
            "schema_version": "1.0",
            "source_digest": files["movements"]["sha256"],
            "source_manifest_digest": manifest_digest,
            "cases": {
                "bank": [
                    {
                        "subject_id": "known",
                        "status": "candidate_review",
                        "alternatives": ["existing"],
                    },
                    {
                        "subject_id": "unresolved",
                        "status": "candidate_review",
                        "alternatives": ["new"],
                    },
                ]
            },
        }
        result_ref = write(self.root, "run/result.json", result)
        write(
            self.root,
            "run/checkpoint.json",
            {
                "schema_version": "1.0",
                "package": {"manifest_digest": manifest_digest},
                "artifacts": {
                    "result": {"path": "result.json", "sha256": result_ref["sha256"]}
                },
            },
        )
        self.board("SYNC-05")
        for filename in ("DECISIONS.md", "BUSINESS_RULES.md", "SESSION_HANDOFF.md"):
            (self.root / filename).write_text("REC-03\nSynthetic note\n")
        known = write(
            self.root,
            "assisted/known.json",
            {"controls": [["charge:observation:known", 3, "-10.25"]]},
        )
        after = write(self.root, "assisted/after.json", self.snapshot)
        missing = write(
            self.root,
            "assisted/missing.json",
            {"controls": [["charge:observation:missing", 4, "-5.00"]]},
        )

        def ref(item, role):
            return {
                "path": item["path"],
                "role": role,
                "actual_sha256": item["sha256"],
                "issue": None,
            }

        self.events = [
            dict(
                event_id=1,
                entity_id="known",
                path=known["path"],
                evidence_type="assisted",
                recorded_state="historical",
                observed_state="unresolved",
                write={"state": "unknown"},
                references=[ref(known, "intent"), ref(after, "snapshot_after")],
            ),
            dict(
                event_id=2,
                entity_id="missing",
                path=missing["path"],
                evidence_type="assisted",
                recorded_state="unresolved",
                observed_state="unresolved",
                write={"state": "unknown"},
                references=[ref(missing, "intent")],
            ),
        ]
        self.history()

    def board(self, next_card):
        rows = [
            "| 1 | [REC-03](https://github.com/example/project/issues/1) | Prior | Done | — |",
            f"| 2 | [{next_card}](https://github.com/example/project/issues/2) | Next | Backlog | REC-03 |",
        ]
        (self.root / "GITHUB_TRACKING.md").write_text("\n".join(rows))
        (self.root / "PENDING_WORK.md").write_text(
            f"1. [{next_card}](https://github.com/example/project/issues/2) first; REC-03 completed.\n"
        )

    def history(self):
        self.report = {
            "schema_version": "1.0",
            "events": self.events,
            "latest": self.events,
            "latest_states": {"unresolved": len(self.events)},
            "states": {"unresolved": len(self.events)},
        }
        self.report_ref = write(self.root, "history.json", self.report)

    def build(self, **kwargs):
        return handoff.build(
            self.root,
            report="history.json",
            report_sha=self.report_ref["sha256"],
            checkpoint="run/checkpoint.json",
            **kwargs,
        )

    def test_clean_generation_repeat_and_stale_metadata(self):
        summary, index = self.build()
        self.assertEqual(summary["counts"]["rows"], 1)
        self.assertEqual(summary["period_totals_ars"][0]["difference"], "2.050")
        self.assertEqual(summary["live_freshness"]["state"], "not_verified_live")
        self.assertEqual(
            summary["assisted_states"],
            {
                "local_effect_matches_historical_capture": 1,
                "effects_missing_locally": 1,
            },
        )
        self.assertEqual(summary["next_unresolved_case"]["kind"], "assisted_batch")
        generation, changed = handoff.publish(self.root, summary, index)
        self.assertTrue(changed)
        self.assertTrue(handoff.verify_generated(self.root))
        pointer = self.root / handoff.OUTPUT / "current.json"
        original = pointer.read_bytes()
        stamp = pointer.stat().st_mtime_ns
        self.assertEqual(handoff.publish(self.root, *self.build()), (generation, False))
        self.assertEqual(pointer.read_bytes(), original)
        self.assertEqual(pointer.stat().st_mtime_ns, stamp)
        (self.root / "DECISIONS.md").write_text("Updated decision evidence\n")
        with self.assertRaisesRegex(ValueError, "Stale generated handoff input"):
            handoff.verify_generated(self.root)
        (self.root / "snapshot.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.build()

    def test_interrupted_publication_keeps_previous_pointer(self):
        handoff.publish(self.root, *self.build())
        pointer = self.root / handoff.OUTPUT / "current.json"
        previous = pointer.read_bytes()
        self.board("ORCH-07")
        summary, index = self.build()
        original_write = handoff.atomic_write

        def fail_pointer(path, content):
            if path.resolve() == pointer.resolve():
                raise OSError("synthetic interruption before publish")
            return original_write(path, content)

        with patch.object(handoff, "atomic_write", side_effect=fail_pointer):
            with self.assertRaises(OSError):
                handoff.publish(self.root, summary, index)
        self.assertEqual(pointer.read_bytes(), previous)
        self.assertTrue(handoff.publish(self.root, summary, index)[1])
        self.assertTrue(handoff.verify_generated(self.root))
        self.assertEqual(summary["next_card"]["card"], "ORCH-07")

    def test_live_receipt_matches_or_signals_newer_result(self):
        receipt = {
            "schema_version": "1.0",
            "sheet_id": self.snapshot["sheet_id"],
            "observed_at": "2025-01-31T12:00:00Z",
            "remote_revision": "synthetic-r1",
            "local_state_sha256": handoff.hash_file(self.root / "state.json"),
            "files": {
                key: self.state["files"][key]
                for key in ("snapshot", "relations", "free")
            },
        }
        write(self.root, "receipt.json", receipt)
        self.assertEqual(
            self.build(receipt="receipt.json")[0]["live_freshness"]["state"],
            "matches_at_recorded_read",
        )
        receipt["remote_revision"] = "synthetic-r2"
        receipt["files"] = {
            "snapshot": write(
                self.root,
                "live/snapshot.json",
                {**self.snapshot, "rows": self.snapshot["rows"] + [row(4, "-5.00")]},
            ),
            "relations": write(
                self.root,
                "live/relations.json",
                self.relations
                + [
                    {
                        "row": 4,
                        "import_key": "charge:observation:missing",
                        "allocation": "-5.00",
                    }
                ],
            ),
            "free": write(self.root, "live/free.json", [5]),
        }
        write(self.root, "receipt.json", receipt)
        summary, _ = self.build(receipt="receipt.json")
        self.assertEqual(summary["live_freshness"]["state"], "different_remote_result")
        self.assertEqual(summary["next_unresolved_case"]["kind"], "freshness")
        self.assertEqual(summary["counts"]["rows"], 1)
        receipt["local_state_sha256"] = "0" * 64
        write(self.root, "receipt.json", receipt)
        self.assertEqual(
            self.build(receipt="receipt.json")[0]["live_freshness"]["state"],
            "stale_receipt",
        )
        receipt["sheet_id"] = "another-destination"
        write(self.root, "receipt.json", receipt)
        with self.assertRaisesRegex(ValueError, "destination"):
            self.build(receipt="receipt.json")

    def test_contradictory_reports_and_pending_candidate(self):
        self.events.pop()
        self.history()
        summary, index = self.build()
        self.assertEqual(summary["next_unresolved_case"]["subject_id"], "unresolved")
        self.assertFalse(summary["next_unresolved_case"]["owner_question"])
        generation, _ = handoff.publish(self.root, summary, index)
        (
            self.root / handoff.OUTPUT / "versions" / generation / "summary.md"
        ).write_text("Contradiction")
        with self.assertRaisesRegex(ValueError, "Contradictory generated"):
            handoff.verify_generated(self.root)
        self.report["latest_states"] = {"complete": 1}
        self.report_ref = write(self.root, "history.json", self.report)
        with self.assertRaisesRegex(ValueError, "Contradictory history"):
            self.build()
