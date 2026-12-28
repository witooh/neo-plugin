"""AGENTS.md is the one rule file. CLAUDE.md is a symlink to it that git ignores: scaffold.py makes it, initcheck.py checks it.

Run: python3 skills/init-project/assets/test_rulefiles.py   (needs git; does not need Go)
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ASSETS = Path(__file__).resolve().parent
sys.path.insert(0, str(ASSETS))

import initcheck  # noqa: E402

IDENTITY = ["--module-path", "demo.test/fees", "--service-name", "fees-service", "--service-id", "NEOFEE",
            "--error-prefix", "FEE"]
GIT = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, env=GIT, capture_output=True, text=True, check=True).stdout


class TempDir(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rulefiles-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        os.environ.update({k: GIT[k] for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM")})


class Problems(TempDir):
    def setUp(self):
        super().setUp()
        (self.tmp / "AGENTS.md").write_text("# AGENTS.md\n")
        self.claude = self.tmp / "CLAUDE.md"
        self.claude.symlink_to("AGENTS.md")
        git(self.tmp, "init", "-q")
        self.ignore("CLAUDE.md\n")

    def ignore(self, text):
        (self.tmp / ".gitignore").write_text(text)

    def assert_right(self):
        self.assertEqual(initcheck.rule_file_problems(self.tmp), ([], []))

    def assert_problem(self, text):
        self.assertIn(text, "\n".join(initcheck.rule_file_problems(self.tmp)[0]))

    def assert_only_note(self, text):
        problems, notes = initcheck.rule_file_problems(self.tmp)
        self.assertEqual(problems, [])
        self.assertIn(text, "\n".join(notes))

    def relink(self, to):
        self.claude.unlink()
        self.claude.symlink_to(to)

    def copy(self):
        self.claude.unlink()
        shutil.copy(self.tmp / "AGENTS.md", self.claude)

    def test_ignored_link_to_the_real_file_is_right(self):
        self.assert_right()

    def test_folder_outside_git_is_right(self):
        shutil.rmtree(self.tmp / ".git")
        self.assert_right()

    def test_new_clone_and_worktree_without_the_link_are_right(self):
        git(self.tmp, "add", "-A")
        git(self.tmp, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "x")
        for name, args in {"clone": ("clone", "-q", "."), "worktree": ("worktree", "add", "-q", "--detach")}.items():
            with self.subTest(name):
                other = self.tmp / "other" / name
                git(self.tmp, *args, str(other))
                self.assertFalse(os.path.lexists(other / "CLAUDE.md"))
                self.assertTrue((other / "AGENTS.md").is_file())
                self.assertEqual(initcheck.rule_file_problems(other), ([], []))

    def test_copy(self):
        self.copy()
        self.assert_problem("CLAUDE.md is a file of its own")

    def test_link_to_nothing(self):
        self.relink("AGENT.md")
        self.assert_problem("CLAUDE.md links to AGENT.md")

    def test_link_to_another_file(self):
        (self.tmp / "README.md").write_text("x\n")
        self.relink("README.md")
        self.assert_problem("CLAUDE.md links to README.md")

    def test_absolute_link_breaks_when_the_folder_moves(self):
        self.relink(self.tmp / "AGENTS.md")
        self.assert_problem("CLAUDE.md links to /")

    def test_no_agents(self):
        (self.tmp / "AGENTS.md").unlink()
        self.assert_problem("AGENTS.md is missing")

    def test_link_the_other_way_round(self):
        self.claude.unlink()
        (self.tmp / "AGENTS.md").rename(self.claude)
        (self.tmp / "AGENTS.md").symlink_to("CLAUDE.md")
        self.assert_problem("AGENTS.md is a symlink")

    def test_agents_that_git_ignores(self):
        self.ignore("CLAUDE.md\n/AGENTS.md\n")
        self.assert_problem("git ignores AGENTS.md (.gitignore:2)")

    def test_agents_taken_back_in_is_right(self):
        self.ignore("*.md\n!AGENTS.md\n")
        self.assert_right()

    def test_claude_that_gitignore_does_not_name(self):
        for text in ("bin/\n", "*.md\n!AGENTS.md\n!CLAUDE.md\n"):
            with self.subTest(text):
                self.ignore(text)
                self.assert_problem(".gitignore does not ignore CLAUDE.md")

    def test_ignore_rule_on_this_machine_only_does_not_count(self):
        self.ignore("bin/\n")
        (self.tmp / ".git/info/exclude").write_text("CLAUDE.md\n")
        self.assert_problem(".gitignore does not ignore CLAUDE.md")

    def test_tracked_claude_is_for_a_person_to_decide(self):
        for how in ("a link", "a file"):
            with self.subTest(how):
                if how == "a file":
                    self.copy()
                git(self.tmp, "add", "-f", "CLAUDE.md")
                self.assert_only_note("git tracks CLAUDE.md")


class Scaffold(TempDir):
    def scaffold(self, *extra):
        target = self.tmp / "fees"
        r = subprocess.run([sys.executable, "-B", str(ASSETS / "scaffold.py"), "--target-dir", str(target), *IDENTITY,
                            "--no-build", "--no-tidy", *extra], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return target

    def assert_linked(self, target):
        self.assertEqual(os.readlink(target / "CLAUDE.md"), "AGENTS.md")
        self.assertFalse((target / "AGENTS.md").is_symlink())
        self.assertIn(".kiro/steering/INDEX.md", (target / "AGENTS.md").read_text())

    def test_new_project_commits_only_agents(self):
        target = self.scaffold()
        self.assert_linked(target)
        git(target, "add", "-A")
        modes = {line.split("\t")[1]: line[:6] for line in git(target, "ls-files", "-s").splitlines()}
        self.assertEqual((modes.get("AGENTS.md"), modes.get("CLAUDE.md")), ("100644", None))
        self.assertEqual(initcheck.rule_file_problems(target), ([], []))

    def test_force_does_not_write_through_an_old_link(self):
        shared = self.tmp / "shared.md"
        shared.write_text("rules of another project\n")
        (self.tmp / "fees").mkdir()
        for name in ("AGENTS.md", "CLAUDE.md"):
            (self.tmp / "fees" / name).symlink_to(shared)
        self.assert_linked(self.scaffold("--force"))
        self.assertEqual(shared.read_text(), "rules of another project\n")

    def test_initcheck_reports_it(self):
        target = self.scaffold()
        stub = self.tmp / "bin"
        stub.mkdir()
        (stub / "go").write_text("#!/bin/sh\nexit 1\n")
        (stub / "go").chmod(0o755)

        def line():
            r = subprocess.run([sys.executable, "-B", str(ASSETS / "initcheck.py"), "--target-dir", str(target), *IDENTITY],
                               env={**os.environ, "PATH": f"{stub}:{os.environ['PATH']}"}, capture_output=True, text=True)
            return next((text for text in r.stdout.splitlines() if "AGENTS.md is the one rule file" in text), r.stdout)

        self.assertIn("[PASS]", line())
        git(target, "add", "-f", "CLAUDE.md")
        self.assertIn("git tracks CLAUDE.md", line())
        self.assertIn("[FAIL]", line())
        git(target, "rm", "-q", "--cached", "CLAUDE.md")
        (target / "CLAUDE.md").unlink()
        shutil.copy(target / "AGENTS.md", target / "CLAUDE.md")
        self.assertIn("[FAIL]", line())


if __name__ == "__main__":
    unittest.main()
