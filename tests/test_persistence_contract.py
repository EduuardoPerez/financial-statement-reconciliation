"""Synthetic compatibility demonstration for the persistence coordination contract."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

EXAMPLE = (
    Path(__file__).resolve().parents[1]
    / "docs/examples/persistence-v1/compatibility.json"
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PersistenceContractTests(unittest.TestCase):
    def test_owner_stores_revision_and_reversible_publication(self):
        example = json.loads(EXAMPLE.read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            processor = root / "processor.sqlite"
            orchestrator = root / "orchestrator.sqlite"
            backup = root / "processor-backup.sqlite"
            with closing(sqlite3.connect(processor)) as conn, conn:
                conn.execute("PRAGMA foreign_keys=ON")
                conn.execute(
                    "CREATE TABLE observations (id TEXT PRIMARY KEY, amount TEXT NOT NULL, dates TEXT NOT NULL)"
                )
                conn.execute(
                    "CREATE TABLE decisions (revision_id TEXT PRIMARY KEY, observation_id TEXT REFERENCES observations(id), previous_revision_id TEXT REFERENCES decisions(revision_id), payload TEXT NOT NULL)"
                )
                old = example["source"]["old"]
                conn.execute(
                    "INSERT INTO observations VALUES (?, ?, ?)",
                    (old["observation_id"], old["amount"], json.dumps(old["dates"])),
                )
                for decision in example["decisions"]:
                    conn.execute(
                        "INSERT INTO decisions VALUES (?, ?, ?, ?)",
                        (
                            decision["revision_id"],
                            decision["scope"]["observation_id"],
                            decision["previous_revision_id"],
                            json.dumps(decision),
                        ),
                    )
                conn.execute("PRAGMA user_version=1")
                conn.commit()
                self.assertEqual(
                    conn.execute("PRAGMA integrity_check").fetchone()[0], "ok"
                )
                with closing(sqlite3.connect(backup)) as restored, restored:
                    conn.backup(restored)
                self.assertEqual(
                    conn.execute("SELECT amount FROM observations").fetchone()[0],
                    "12.3400",
                )
                with self.assertRaises(RuntimeError), conn:
                    revised = example["source"]["revised"]
                    conn.execute(
                        "INSERT INTO observations VALUES (?, ?, ?)",
                        (
                            revised["observation_id"],
                            revised["amount"],
                            json.dumps(revised["dates"]),
                        ),
                    )
                    raise RuntimeError("synthetic migration interruption")
                self.assertEqual(
                    conn.execute("SELECT count(*) FROM observations").fetchone()[0], 1
                )
                revised = example["source"]["revised"]
                conn.execute(
                    "INSERT INTO observations VALUES (?, ?, ?)",
                    (
                        revised["observation_id"],
                        revised["amount"],
                        json.dumps(revised["dates"]),
                    ),
                )
                conn.commit()
                self.assertEqual(
                    conn.execute("PRAGMA foreign_key_check").fetchall(), []
                )
                self.assertEqual(
                    conn.execute(
                        "SELECT amount FROM observations WHERE id=?",
                        (revised["observation_id"],),
                    ).fetchone()[0],
                    "12.3450",
                )
                decisions = [
                    json.loads(row[0])
                    for row in conn.execute(
                        "SELECT payload FROM decisions ORDER BY revision_id"
                    )
                ]
                self.assertEqual(len(decisions), 3)
                active = [
                    d
                    for d in decisions
                    if d["status"] == "confirmed"
                    and d["scope"]["observation_id"] == revised["observation_id"]
                ]
                self.assertEqual(active, [])  # Changed source is pending re-review.
                legacy = next(d for d in decisions if d["decision_id"] == "legacy-1")
                self.assertIsNone(legacy["decided_at"])
                self.assertIsNone(legacy["actor"])
                self.assertEqual(legacy["status"], "unresolved")
                self.assertEqual(
                    json.loads(
                        conn.execute(
                            "SELECT dates FROM observations WHERE id=?",
                            (old["observation_id"],),
                        ).fetchone()[0]
                    ),
                    old["dates"],
                )
            with closing(sqlite3.connect(backup)) as restored, restored:
                self.assertEqual(
                    restored.execute("PRAGMA integrity_check").fetchone()[0], "ok"
                )
                self.assertEqual(
                    restored.execute("SELECT count(*) FROM observations").fetchone()[0],
                    1,
                )
                self.assertEqual(
                    restored.execute("SELECT count(*) FROM decisions").fetchone()[0], 3
                )
                self.assertEqual(
                    restored.execute("PRAGMA user_version").fetchone()[0], 1
                )
            # The orchestrator records a digest reference, not a foreign table write.
            artifact = root / "decision-artifact.json"
            artifact.write_text(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "owner": "processor",
                        "decisions": decisions,
                    },
                    sort_keys=True,
                )
            )
            with closing(sqlite3.connect(orchestrator)) as conn, conn:
                conn.execute(
                    "CREATE TABLE artifacts (artifact_id TEXT PRIMARY KEY, owner TEXT NOT NULL, digest TEXT NOT NULL)"
                )
                conn.execute(
                    "INSERT INTO artifacts VALUES (?, ?, ?)",
                    ("decision-artifact", "processor", digest(artifact)),
                )
                conn.execute("PRAGMA user_version=1")
            destination = example["destination"]
            old_snapshot = root / "snapshot-r1.json"
            new_snapshot = root / "snapshot-r2.json"
            old_snapshot.write_text(json.dumps(destination["old_snapshot"]))
            new_snapshot.write_text(json.dumps(destination["fresh_snapshot"]))
            pointer = root / "state.json"
            previous = {"snapshot": old_snapshot.name, "sha256": digest(old_snapshot)}
            pointer.write_text(json.dumps(previous))
            self.assertEqual(digest(root / previous["snapshot"]), previous["sha256"])
            self.assertNotEqual(
                destination["old_snapshot"]["revision"],
                destination["fresh_snapshot"]["revision"],
            )
            intent = destination["prior_assisted_intent"]
            fresh = destination["fresh_snapshot"]
            self.assertEqual(len(fresh["rows"]), 1)
            self.assertEqual(
                fresh["rows"][0],
                {k: intent[k] for k in ("row", "amount", "type", "category")},
            )
            self.assertEqual(
                fresh["controls"],
                [
                    {
                        "row": intent["row"],
                        "import_key": intent["import_key"],
                        "allocation": intent["amount"],
                    }
                ],
            )
            staged = root / "state-next.json"
            desired = {"snapshot": new_snapshot.name, "sha256": digest(new_snapshot)}
            staged.write_text(json.dumps(desired))
            self.assertEqual(json.loads(pointer.read_text()), previous)
            staged.replace(pointer)
            self.assertEqual(json.loads(pointer.read_text()), desired)
            self.assertEqual(digest(root / desired["snapshot"]), desired["sha256"])
            self.assertTrue(old_snapshot.is_file())
