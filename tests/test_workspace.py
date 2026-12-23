import json
import subprocess
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / ".agents/skills-config/agent-skills/project-kanban-workflow.toml"


class WorkspaceTests(unittest.TestCase):
    def test_project_coordination(self):
        with PROFILE.open("rb") as stream:
            profile = tomllib.load(stream)
        self.assertEqual(
            profile["project"]["url"],
            "https://github.com/users/EduuardoPerez/projects/1",
        )
        context = profile["context"]
        self.assertTrue(
            (PROFILE.parent / context["project_context_path"]).samefile(
                ROOT / "README.md"
            )
        )
        index = (PROFILE.parent / context["handoff_index_path"]).resolve()
        self.assertEqual(index, ROOT / ".local-notes/financial-reconciliation/index.md")

    def test_private_and_independent_directories_are_ignored(self):
        for directory in (
            ".local-notes",
            "financial-statement-processor",
            "financial-statement-sheets-sync",
            "financial-statement-orchestrator",
            "financial-statement-gmail",
        ):
            with self.subTest(directory=directory):
                subprocess.run(
                    ["git", "check-ignore", "-q", directory + "/example"],
                    cwd=ROOT,
                    check=True,
                )

    def test_editor_roots_and_task_directories(self):
        workspace = json.loads((ROOT / "reconciliation.code-workspace").read_text())
        roots = {folder["name"]: folder["path"] for folder in workspace["folders"]}
        self.assertEqual(
            roots,
            {
                "Reconciliation": ".",
                "Processor": "financial-statement-processor",
                "Sheets sync": "financial-statement-sheets-sync",
                "Orchestrator": "financial-statement-orchestrator",
                "Gmail": "financial-statement-gmail",
            },
        )
        tasks = workspace["tasks"]["tasks"]
        expected = {
            f"{component}: {action}"
            for component in ("Processor", "Sheets sync", "Orchestrator", "Gmail")
            for action in ("tests", "quality")
        }
        self.assertEqual({task["label"] for task in tasks}, expected)
        for task in tasks:
            component = task["label"].split(":")[0]
            self.assertEqual(
                task["options"]["cwd"], "${workspaceFolder:" + component + "}"
            )

    def test_repository_skill_is_discoverable(self):
        skill = Path(".agents/skills/reconciliation-dev-setup/SKILL.md")
        self.assertIn(skill.as_posix(), (ROOT / "AGENTS.md").read_text())
        start, metadata, body = (ROOT / skill).read_text().split("---", 2)
        self.assertFalse(start)
        fields = dict(line.split(": ", 1) for line in metadata.strip().splitlines())
        self.assertEqual(fields["name"], skill.parent.name)
        self.assertTrue(fields["description"].strip())
        self.assertIn("./scripts/setup-dev.sh", body)
        self.assertIn("configuration-assistant/SKILL.md", body)
