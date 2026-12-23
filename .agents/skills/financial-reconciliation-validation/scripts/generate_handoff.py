"""Generate a private continuity projection without modifying source evidence."""

import argparse
import csv
import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from compare_totals import compare
from inspect_state import PRIVATE, inspect, validate_snapshot

OUTPUT = "handoff-generated"
CARD = re.compile(r"\[([A-Z]+-\d+)\]\((https://github\.com/[^)]+)\)")


def canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


def digest(content):
    return hashlib.sha256(content).hexdigest()


def hash_file(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class Evidence:
    def __init__(self, root):
        self.root = root.resolve()
        self.files = {}

    def path(self, relative):
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("Unsafe private evidence path")
        resolved = (self.root / path).resolve()
        if self.root not in resolved.parents or (self.root / path).is_symlink():
            raise ValueError("External or symlinked private evidence")
        return resolved

    def track(self, relative, role, *, required=True, expected=None):
        relative = Path(relative).as_posix()
        path = self.path(relative)
        actual = hash_file(path) if path.is_file() else None
        previous = self.files.setdefault(relative, {"sha256": actual, "roles": []})
        if previous["sha256"] != actual:
            raise ValueError("Evidence changed during generation: " + relative)
        if role not in previous["roles"]:
            previous["roles"].append(role)
        if actual is None and required:
            raise ValueError("Missing evidence: " + relative)
        if expected is not None and expected != actual:
            raise ValueError("Stale evidence: " + relative)
        return path if actual is not None else None

    def read(self, relative, role, **kwargs):
        path = self.track(relative, role, **kwargs)
        return json.loads(path.read_text(encoding="utf-8")) if path else None

    def index(self):
        return {
            key: {"sha256": value["sha256"], "roles": sorted(value["roles"])}
            for key, value in sorted(self.files.items())
        }


def select_card(evidence):
    tracking = evidence.track("GITHUB_TRACKING.md", "recorded_board").read_text()
    pending = evidence.track("PENDING_WORK.md", "pending_work").read_text()
    cards = []
    for line in tracking.splitlines():
        parts = line.split("|")
        if len(parts) < 6 or not parts[1].strip().isdigit():
            continue
        match = CARD.fullmatch(parts[2].strip())
        if match:
            cards.append((int(parts[1]), match[1], match[2], parts[4].strip()))
    if not cards or len({x[1] for x in cards}) != len(cards):
        raise ValueError("Missing or contradictory recorded board order")
    remaining = [item for item in sorted(cards) if item[3] != "Done"]
    if not remaining:
        return None
    first = remaining[0]
    reference = next(
        (CARD.search(line) for line in pending.splitlines() if line.startswith("1. ")),
        None,
    )
    if reference is None or reference[1] != first[1]:
        raise ValueError("Pending work contradicts recorded board order")
    return {
        "order": first[0],
        "card": first[1],
        "url": first[2],
        "recorded_status": first[3],
        "live_board_verified": False,
    }


def normalized_row(row):
    value = json.loads(json.dumps(row))
    value["cells"]["D"]["effective"] = Decimal(str(value["cells"]["D"]["effective"]))
    return value


def relation_value(item):
    return item["import_key"], item["row"], Decimal(str(item["allocation"]))


def live_status(evidence, state, data, receipt):
    if receipt is None:
        return {
            "state": "not_verified_live",
            "observed_at": None,
            "remote_revision": None,
        }
    info = evidence.read(receipt, "live_receipt")
    if info["schema_version"] != "1.0" or info["sheet_id"] != data["snapshot"].get(
        "sheet_id"
    ):
        raise ValueError("Live receipt destination or version differs")
    when = datetime.fromisoformat(info["observed_at"])
    if when.utcoffset() is None or not info["remote_revision"]:
        raise ValueError("Live receipt lacks an offset-aware read time or revision")
    result = {
        "observed_at": info["observed_at"],
        "remote_revision": info["remote_revision"],
    }
    if info["local_state_sha256"] != evidence.files["state.json"]["sha256"]:
        return {**result, "state": "stale_receipt"}
    remote = {
        key: evidence.read(
            info["files"][key]["path"],
            "live_" + key,
            expected=info["files"][key]["sha256"],
        )
        for key in ("snapshot", "relations", "free")
    }
    if remote["snapshot"].get("sheet_id") != info["sheet_id"]:
        raise ValueError("Live receipt snapshot contradicts destination")
    rows = validate_snapshot(remote["snapshot"], remote["relations"], remote["free"])
    old = {r["row"]: r for r in data["snapshot"]["rows"]}
    same = (
        {k: normalized_row(v) for k, v in rows.items()}
        == {k: normalized_row(v) for k, v in old.items()}
        and {relation_value(r) for r in remote["relations"]}
        == {relation_value(r) for r in data["relations"]}
        and set(remote["free"]) == set(data["free"])
    )
    return {
        **result,
        "state": "matches_at_recorded_read" if same else "different_remote_result",
        "remote_rows": len(rows),
        "remote_allocations": len(remote["relations"]),
    }


def history_report(evidence, database, report, report_sha, orchestrator):
    if database is not None:
        path = evidence.track(database, "orchestrator_history")
        env = os.environ.copy()
        env["PYTHONPATH"] = str(orchestrator / "src")
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "financial_statement_orchestrator",
                "history-status",
                str(path),
            ],
            cwd=orchestrator,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(proc.stdout)
        evidence.track(database, "orchestrator_history")
        source = "verified_history_database"
    elif report is not None:
        if not report_sha:
            raise ValueError("A manual history report requires its expected digest")
        result = evidence.read(report, "captured_history_report", expected=report_sha)
        source = "digest_checked_captured_report"
    else:
        return [], "unavailable"
    if result["schema_version"] != "1.0":
        raise ValueError("Unsupported history status version")
    latest = {}
    ids = set()
    for record in result["events"]:
        if record["event_id"] in ids:
            raise ValueError("Duplicate history event")
        ids.add(record["event_id"])
        key = record["entity_id"]
        if key not in latest or record["event_id"] > latest[key]["event_id"]:
            latest[key] = record
    if sorted(result["latest"], key=lambda item: item["entity_id"]) != [
        latest[key] for key in sorted(latest)
    ] or result["latest_states"] != dict(
        Counter(item["observed_state"] for item in latest.values())
    ):
        raise ValueError("Contradictory history status projection")
    if result["states"] != dict(
        Counter(item["observed_state"] for item in result["events"])
    ):
        raise ValueError("Contradictory history state totals")
    return sorted(
        latest.values(), key=lambda item: (item.get("path") or "", item["entity_id"])
    ), source


def expected_controls(intent):
    if isinstance(intent, list):
        if not all(isinstance(item, dict) and "control" in item for item in intent):
            raise ValueError("Unsupported historic intent list")
        intent = {"controls": [item["control"] for item in intent]}
    if not isinstance(intent, dict):
        return [], []
    controls = intent.get("controls", intent.get("allocations", []))
    if "control" in intent:
        controls = [intent["control"]]
    triples = []
    for item in controls:
        if isinstance(item, dict):
            triples.append(relation_value(item))
        elif isinstance(item, list) and len(item) == 3:
            triples.append((item[0], int(item[1]), Decimal(str(item[2]))))
        else:
            raise ValueError("Unrecognized control intent")
    keys = intent.get("import_keys", [])
    if not isinstance(keys, list) or any(not isinstance(k, str) or not k for k in keys):
        raise ValueError("Invalid import key intent")
    if len({(key, row) for key, row, _ in triples}) != len(triples) or any(
        not amount.is_finite() for _, _, amount in triples
    ):
        raise ValueError("Invalid control intent allocations")
    return triples, keys


def preview_controls(evidence, intent, keys, refs, sheet_id):
    ref = next((item for item in refs if item["role"] == "preview"), None)
    if ref is None:
        return []
    if ref["issue"] or not ref["actual_sha256"]:
        raise ValueError("Unverified historical preview")
    preview = evidence.read(
        ref["path"], "assisted_preview", expected=ref["actual_sha256"]
    )
    preview_digest = preview.get("preview_digest")
    if (
        not preview_digest
        or preview_digest != intent.get("preview_digest")
        or preview_digest
        != digest(
            canonical({k: v for k, v in preview.items() if k != "preview_digest"})
        )
        or preview.get("sheet_id") != sheet_id
    ):
        raise ValueError("Historical preview does not match intent")
    proposals = [item for item in preview["proposals"] if item["import_key"] in keys]
    if len(proposals) != len(set(keys)) or {
        item["import_key"] for item in proposals
    } != set(keys):
        raise ValueError("Historical preview does not cover exact keys")
    controls = []
    for item in proposals:
        if item["action"] == "create":
            for part in item.get("category_allocations", [item]):
                controls.append(
                    (
                        item["import_key"],
                        part["target_row"],
                        Decimal(str(part["budget_amount"])),
                    )
                )
        elif item["action"] in {"link", "correction"}:
            for part in item["accepted_rows"]:
                controls.append(
                    (item["import_key"], part["row"], Decimal(str(part["allocation"])))
                )
        else:
            raise ValueError("Historical preview contains non-writable choice")
    if len({(key, row) for key, row, _ in controls}) != len(controls) or any(
        type(row) is not int or not amount.is_finite() for _, row, amount in controls
    ):
        raise ValueError("Invalid historical preview allocations")
    if {item[0] for item in controls} != set(keys):
        raise ValueError("Historical preview has incomplete allocation evidence")
    return controls


def assisted_checks(evidence, records, data):
    actual = {relation_value(r) for r in data["relations"]}
    keys = {r[0] for r in actual}
    rows = {r["row"]: r for r in data["snapshot"]["rows"]}
    outcomes = []
    for record in records:
        if record["evidence_type"] != "assisted":
            continue
        status = "unresolved_intent"
        refs = record["references"]
        try:
            ref = next(r for r in refs if r["role"] == "intent")
            if ref["issue"] or not ref["actual_sha256"]:
                raise ValueError("Unverified historical intent")
            intent = evidence.read(
                ref["path"], "assisted_intent", expected=ref["actual_sha256"]
            )
            expected, import_keys = expected_controls(intent)
            if not expected and import_keys:
                expected = preview_controls(
                    evidence,
                    intent,
                    import_keys,
                    refs,
                    data["snapshot"].get("sheet_id"),
                )
            wanted = set(import_keys) | {x[0] for x in expected}
            if wanted:
                present = wanted & keys
                if not present:
                    status = "effects_missing_locally"
                elif present != wanted or (expected and not set(expected) <= actual):
                    status = "partial_or_conflicting_controls"
                elif expected and {r for r in actual if r[0] in wanted} == set(
                    expected
                ):
                    after = [ref for ref in refs if ref["role"] == "snapshot_after"]
                    if not after:
                        status = "controls_present_readback_needed"
                    else:
                        numbers = {x[1] for x in expected}
                        matches = []
                        for capture in after:
                            if capture["issue"] or not capture["actual_sha256"]:
                                raise ValueError("Unverified historical capture")
                            snapshot = evidence.read(
                                capture["path"],
                                "assisted_after",
                                expected=capture["actual_sha256"],
                            )
                            if snapshot.get("sheet_id") != data["snapshot"].get(
                                "sheet_id"
                            ):
                                raise ValueError(
                                    "Historical capture destination differs"
                                )
                            historic = {r["row"]: r for r in snapshot["rows"]}
                            matches.append(
                                all(
                                    number in historic
                                    and number in rows
                                    and normalized_row(historic[number])
                                    == normalized_row(rows[number])
                                    for number in numbers
                                )
                            )
                        status = (
                            "local_effect_matches_historical_capture"
                            if all(matches)
                            else "local_rows_changed_or_missing"
                        )
                elif expected:
                    status = "partial_or_conflicting_controls"
                else:
                    status = "keys_present_allocations_unverified"
        except (ValueError, KeyError, TypeError, InvalidOperation, StopIteration):
            status = "unresolved_or_stale_intent"
        outcomes.append(
            {
                "path": record["path"],
                "historical_outcome": record["recorded_state"],
                "status": status,
                "remote_verified_now": False,
            }
        )
    return outcomes


def next_case(evidence, state, data, checkpoint, assisted, records, live):
    if live["state"] in {"different_remote_result", "stale_receipt"}:
        return {"kind": "freshness", "reason": live["state"]}
    for record in records:
        if record["write"].get("state") == "uncertain":
            return {
                "kind": "uncertain_checkpoint",
                "path": record.get("path"),
                "reason": "verify exact remote effect before any retry",
            }
    priority = {
        "partial_or_conflicting_controls": 0,
        "effects_missing_locally": 1,
        "local_rows_changed_or_missing": 2,
        "unresolved_or_stale_intent": 3,
    }
    for item in sorted(
        assisted, key=lambda value: (priority.get(value["status"], 4), value["path"])
    ):
        if item["status"] != "local_effect_matches_historical_capture":
            return {
                "kind": "assisted_batch",
                "path": item["path"],
                "reason": item["status"],
                "owner_question": False,
            }
    if checkpoint is None:
        return {
            "kind": "unresolved",
            "reason": "No pinned reconciliation result available",
        }
    cp = evidence.read(checkpoint, "result_checkpoint")
    if cp["schema_version"] != "1.0":
        raise ValueError("Unsupported result checkpoint version")
    parent = Path(checkpoint).parent
    result_ref = cp["artifacts"]["result"]
    result = evidence.read(
        parent / result_ref["path"],
        "reconciliation_result",
        expected=result_ref["sha256"],
    )
    if result["schema_version"] != "1.0":
        raise ValueError("Unsupported result version")
    manifest_path = Path(state["files"]["movements"]["path"]).with_name("manifest.json")
    manifest = evidence.read(manifest_path, "source_manifest")
    if (
        manifest["movements"]["sha256"] != state["files"]["movements"]["sha256"]
        or cp["package"]["manifest_digest"] != digest(canonical(manifest))
        or result["source_digest"] != state["files"]["movements"]["sha256"]
        or result["source_manifest_digest"] != digest(canonical(manifest))
    ):
        raise ValueError("Reconciliation result contradicts current source evidence")
    controlled = {
        r["import_key"].removeprefix("charge:observation:") for r in data["relations"]
    }
    candidates = []
    for side, cases in result["cases"].items():
        for case in cases:
            if (
                case["status"]
                not in {"candidate_review", "pending_review", "pending_re_review"}
                or case["subject_id"] in controlled
            ):
                continue
            candidates.append(
                (0 if case["alternatives"] else 1, side, case["subject_id"], case)
            )
    if not candidates:
        return {
            "kind": "unresolved",
            "reason": "No remaining candidate in pinned historical result; audit coverage and current allocations",
        }
    _, side, subject, case = min(candidates, key=lambda item: item[:3])
    return {
        "kind": "historical_review_candidate",
        "side": side,
        "subject_id": subject,
        "status": case["status"],
        "alternatives": case["alternatives"],
        "owner_question": False,
        "reason": "Revalidate current evidence, prior decisions and optional receipts before asking",
    }


def build(
    root,
    *,
    database=None,
    report=None,
    report_sha=None,
    receipt=None,
    checkpoint=None,
    orchestrator=None,
):
    evidence = Evidence(root)
    evidence.track("state.json", "state_pointer")
    state, data = inspect(root)
    for key, info in state["files"].items():
        evidence.track(info["path"], key, expected=info["sha256"])
    validate_snapshot(data["snapshot"], data["relations"], data["free"])
    for name in ("DECISIONS.md", "BUSINESS_RULES.md"):
        evidence.track(name, "historical_decisions")
    card = select_card(evidence)
    records, history_source = history_report(
        evidence, database, report, report_sha, orchestrator
    )
    assisted = assisted_checks(evidence, records, data)
    live = live_status(evidence, state, data, receipt)
    case = next_case(evidence, state, data, checkpoint, assisted, records, live)
    # Validate pinned result evidence even when a higher-priority recovery item wins.
    if checkpoint is not None and case["kind"] != "historical_review_candidate":
        next_case(
            evidence, state, data, checkpoint, [], [], {"state": "not_verified_live"}
        )
    totals = [
        {"period": p, "statement": str(a), "recorded": str(b), "difference": str(c)}
        for p, a, b, c in compare(state, data)
    ]
    index = evidence.index()
    summary = {
        "schema_version": "1.0",
        "offline_integrity": "verified",
        "live_freshness": live,
        "historical_card": state["card"],
        "next_card": card,
        "counts": {
            "rows": len(data["snapshot"]["rows"]),
            "allocations": len(data["relations"]),
            "observations": len(data["movements"]),
            "free": len(data["free"]),
        },
        "period_totals_ars": totals,
        "history_source": history_source,
        "history_states": dict(Counter(r["observed_state"] for r in records)),
        "assisted_states": dict(Counter(x["status"] for x in assisted)),
        "assisted_evidence": assisted,
        "next_unresolved_case": case,
        "evidence_sha256": digest(canonical(index)),
    }
    return summary, index


def files(summary, index):
    out = io.StringIO()
    writer = csv.DictWriter(
        out,
        fieldnames=["period", "statement", "recorded", "difference"],
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(summary["period_totals_ars"])
    card = summary["next_card"]
    counts = summary["counts"]
    lines = [
        "# Current validation handoff",
        "",
        f"Recorded next card: {card['card']} ({card['recorded_status']})"
        if card
        else "No recorded pending card",
        "Verify the live board before selecting work.",
        "",
        f"Offline integrity: {summary['offline_integrity']}",
        f"Live freshness: {summary['live_freshness']['state']}",
        f"History: {summary['history_source']}",
        f"Rows {counts['rows']}; allocations {counts['allocations']}; observations {counts['observations']}; free {counts['free']}",
        "",
        "## Period totals (ARS)",
        "",
        "| Period | Statement | Recorded | Difference |",
        "| --- | ---: | ---: | ---: |",
    ]
    lines.extend(
        f"| {r['period']} | {r['statement']} | {r['recorded']} | {r['difference']} |"
        for r in summary["period_totals_ars"]
    )
    lines.extend(
        [
            "",
            "## Recovery and review",
            "",
            f"Assisted evidence: {json.dumps(summary['assisted_states'], sort_keys=True)}",
            f"Next investigation: {json.dumps(summary['next_unresolved_case'], sort_keys=True)}",
            "",
            "Use the pinned evidence index and historical decisions. Check authorized receipt evidence before an owner question. No new approval or write is authorized.",
            "",
        ]
    )
    return {
        "summary.json": canonical(summary) + b"\n",
        "summary.md": "\n".join(lines).encode(),
        "period-totals.csv": out.getvalue().encode(),
        "evidence-index.json": canonical(index) + b"\n",
    }


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        name = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


@contextmanager
def lock(path):
    with path.open("a+b") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def publish(root, summary, index):
    root = root.resolve()
    if root.name != "financial-reconciliation" or root.parent.name != ".local-notes":
        raise ValueError(
            "Generated private reports must stay under .local-notes/financial-reconciliation"
        )
    output = root / OUTPUT
    if output.is_symlink() or (output / "versions").is_symlink():
        raise ValueError("Unsafe handoff output directory")
    versions = output / "versions"
    versions.mkdir(parents=True, exist_ok=True, mode=0o700)
    output.chmod(0o700)
    versions.chmod(0o700)
    artifacts = files(summary, index)
    hashes = {name: digest(content) for name, content in artifacts.items()}
    generation = digest(canonical(hashes))
    target = versions / generation
    pointer = output / "current.json"
    desired = (
        canonical({"schema_version": "1.0", "generation": generation, "files": hashes})
        + b"\n"
    )
    with lock(output / ".lock"):
        if pointer.is_symlink():
            raise ValueError("Unsafe current handoff pointer")
        # Recheck source metadata immediately before publication.
        verify_index(root, index)
        if target.exists():
            if target.is_symlink() or any(
                hash_file(target / name) != value for name, value in hashes.items()
            ):
                raise ValueError("Existing generation differs from its digest")
        else:
            stage = Path(tempfile.mkdtemp(dir=versions))
            try:
                for name, content in artifacts.items():
                    atomic_write(stage / name, content)
                os.rename(stage, target)
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
        if pointer.is_file() and pointer.read_bytes() == desired:
            return generation, False
        atomic_write(pointer, desired)
    return generation, True


def verify_index(root, index):
    evidence = Evidence(root)
    for relative, item in index.items():
        path = evidence.path(relative)
        actual = hash_file(path) if path.is_file() else None
        if actual != item["sha256"]:
            raise ValueError("Stale generated handoff input: " + relative)


def verify_generated(root):
    root = root.resolve()
    pointer = root / OUTPUT / "current.json"
    if not pointer.exists():
        return False
    if pointer.is_symlink() or (root / OUTPUT).is_symlink():
        raise ValueError("Unsafe current handoff pointer")
    value = json.loads(pointer.read_text())
    if (
        value["schema_version"] != "1.0"
        or value["generation"] != digest(canonical(value["files"]))
        or set(value["files"])
        != {"summary.json", "summary.md", "period-totals.csv", "evidence-index.json"}
    ):
        raise ValueError("Invalid generated handoff pointer")
    generation = root / OUTPUT / "versions" / value["generation"]
    if generation.is_symlink() or not generation.resolve().is_relative_to(root):
        raise ValueError("Unsafe handoff generation")
    for name, expected in value["files"].items():
        if (generation / name).is_symlink() or hash_file(generation / name) != expected:
            raise ValueError("Contradictory generated handoff artifact: " + name)
    index = json.loads((generation / "evidence-index.json").read_text())
    summary = json.loads((generation / "summary.json").read_text())
    if summary["evidence_sha256"] != digest(canonical(index)) or any(
        digest(content) != value["files"][name]
        for name, content in files(summary, index).items()
    ):
        raise ValueError("Contradictory generated handoff summary")
    verify_index(root, index)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=PRIVATE)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--history-db")
    group.add_argument("--history-report")
    parser.add_argument("--history-sha256")
    parser.add_argument("--live-receipt")
    parser.add_argument("--result-checkpoint")
    args = parser.parse_args()
    root = args.root.resolve()
    state, _ = inspect(root)
    checkpoint = args.result_checkpoint
    if checkpoint is None:
        candidate = (
            Path(state["files"]["movements"]["path"]).parent.parent / "checkpoint.json"
        )
        if (root / candidate).is_file():
            checkpoint = str(candidate)
    database = args.history_db
    if (
        database is None
        and args.history_report is None
        and (root / "orch07-evidence").is_dir()
    ):
        database = "orch07-evidence/history.sqlite"
    summary, index = build(
        root,
        database=database,
        report=args.history_report,
        report_sha=args.history_sha256,
        receipt=args.live_receipt,
        checkpoint=checkpoint,
        orchestrator=root.parent.parent / "financial-statement-orchestrator",
    )
    generation, changed = publish(root, summary, index)
    print("Generated" if changed else "Unchanged", generation)


if __name__ == "__main__":
    main()
