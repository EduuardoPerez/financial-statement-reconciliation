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
        self.assertEqual(profile["project"]["url"], "https://github.com/users/EduuardoPerez/projects/1")
        context = profile["context"]
        self.assertTrue((PROFILE.parent / context["project_context_path"]).samefile(ROOT / "README.md"))
        index = (PROFILE.parent / context["handoff_index_path"]).resolve()
        self.assertEqual(index, ROOT / ".local-notes/financial-reconciliation/index.md")

    def test_private_and_independent_directories_are_ignored(self):
        for directory in (".local-notes", "financial-statement-processor",
                          "financial-statement-sheets-sync", "financial-statement-orchestrator"):
            with self.subTest(directory=directory):
                subprocess.run(["git", "check-ignore", "-q", directory + "/example"], cwd=ROOT, check=True)
