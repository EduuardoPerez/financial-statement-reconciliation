import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_workspace import ROOT

COMPONENTS = (
    "financial-statement-processor",
    "financial-statement-sheets-sync",
    "financial-statement-orchestrator",
    "financial-statement-gmail",
)
OWNER = "EduuardoPerez"


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.workspace = self.base / "workspace with spaces"
        self.script = self.workspace / "scripts/setup-dev.sh"
        self.script.parent.mkdir(parents=True)
        shutil.copy2(ROOT / "scripts/setup-dev.sh", self.script)
        self.log = self.base / "sync.log"
        self.env = dict(
            os.environ,
            GIT_CONFIG_GLOBAL=str(self.base / "gitconfig"),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="file",
            GIT_TERMINAL_PROMPT="0",
            SYNC_LOG=str(self.log),
        )
        uv = self.base / "uv"
        uv.write_text(
            '#!/bin/sh\n[ "$*" = "sync --locked --all-groups" ] || [ "$*" = "sync --locked --all-groups --no-editable" ] || exit 2\n'
            'basename "$PWD" >> "$SYNC_LOG"\n[ "${FAIL_IN:-}" != "${PWD##*/}" ]\n'
        )
        uv.chmod(0o755)
        self.env["PATH"] = str(self.base) + os.pathsep + self.env["PATH"]
        for name in COMPONENTS:
            source = self.base / name
            self.git(self.base, "init", "-b", "main", str(source))
            (source / "tracked").write_text("original\n")
            self.git(source, "add", "tracked")
            self.git(
                source,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.org",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-m",
                "fixture",
            )
            self.git(
                self.base,
                "config",
                "--global",
                f"url.{source.as_uri()}.insteadOf",
                f"https://github.com/{OWNER}/{name}.git",
            )

    def git(self, cwd, *args):
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=self.env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    def setup_command(self, **env):
        return subprocess.run(
            [str(self.script)],
            cwd=self.base,
            capture_output=True,
            text=True,
            env={**self.env, **env},
        )

    def test_install_and_repeat_with_local_work(self):
        result = self.setup_command()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            str(self.workspace / "reconciliation.code-workspace"), result.stdout
        )
        component = self.workspace / COMPONENTS[0]
        self.git(component, "switch", "-c", "local")
        self.git(
            component,
            "config",
            "remote.origin.url",
            f"git@github.com:{OWNER}/{component.name}.git",
        )
        (component / "tracked").write_text("edited")
        (component / "private").write_text("local")
        head = self.git(component, "rev-parse", "HEAD")
        result = self.setup_command()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(component, "branch", "--show-current"), "local")
        self.assertEqual(self.git(component, "rev-parse", "HEAD"), head)
        self.assertEqual((component / "tracked").read_text(), "edited")
        self.assertEqual((component / "private").read_text(), "local")
        self.assertEqual(self.log.read_text().splitlines(), list(COMPONENTS) * 2)

    def test_foreign_directory_nested_git_and_wrong_origin(self):
        self.git(self.workspace, "init")
        name = COMPONENTS[0]
        target = self.workspace / name
        target.mkdir()
        marker = target / "private"
        marker.write_text("preserve")
        for case in ("nested", "wrong origin"):
            with self.subTest(case=case):
                if case == "wrong origin":
                    self.git(
                        self.base,
                        "clone",
                        str(self.base / name),
                        str(self.base / "foreign"),
                    )
                    shutil.move(self.base / "foreign/.git", target / ".git")
                    self.git(
                        target,
                        "remote",
                        "set-url",
                        "origin",
                        f"https://github.com/other/{name}.git",
                    )
                result = self.setup_command()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(name, result.stderr)
                self.assertEqual(marker.read_text(), "preserve")
                self.assertFalse(self.log.exists())

    def test_resume_after_partial_sync(self):
        result = self.setup_command(FAIL_IN=COMPONENTS[-1])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(COMPONENTS[-1], result.stderr)
        first = self.workspace / COMPONENTS[0]
        (first / "private").write_text("preserve")
        result = self.setup_command()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((first / "private").read_text(), "preserve")
        self.assertEqual(self.log.read_text().splitlines(), list(COMPONENTS) * 2)
