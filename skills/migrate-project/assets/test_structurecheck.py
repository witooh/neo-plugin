"""structurecheck.py reports drift when a migrated repo does not have AGENTS.md as its one rule file, or when its
lint rules deny a config path that is not where this repo keeps its config.

Run: python3 skills/migrate-project/assets/test_structurecheck.py   (needs git)
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "structurecheck.py"
DIRS = ("cmd/api", "config", "internal/adapters", "internal/core/domain", "internal/core/usecase",
        "internal/delivery/http", ".kiro/steering")
LINT = """linters:
  settings:
    depguard:
      rules:
        core:
          files:
            - "**/internal/core/**"
          deny:
{core}
        pkg:
          files:
            - "${{base-path}}/pkg/**"
          deny:
            - pkg: demo.test/fees/internal
{pkg}
"""


def lint_config(core, pkg):
    def deny(paths):
        return "\n".join(f"            - pkg: demo.test/fees/{p}\n              desc: \"x\"" for p in paths)
    return LINT.format(core=deny(core), pkg=deny(pkg))


class Target(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="structurecheck-")).resolve()
        self.addCleanup(shutil.rmtree, self.root)
        for name in DIRS:
            (self.root / name).mkdir(parents=True)
        for name, text in {"go.mod": "module demo.test/fees\n", ".golangci.yaml": "demo.test/fees/internal\n",
                           ".kiro/steering/INDEX.md": "x\n", ".kiro/steering/structure.md": "x\n",
                           "AGENTS.md": "# AGENTS.md\n", ".gitignore": "CLAUDE.md\n"}.items():
            (self.root / name).write_text(text)
        self.claude = self.root / "CLAUDE.md"
        self.claude.symlink_to("AGENTS.md")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def check(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "--target-dir", str(self.root)], capture_output=True, text=True,
                           env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull})
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout

    def assert_drift(self, text):
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertRegex(out, rf"DRIFT  {text}")


class RuleFiles(Target):
    def test_conforms(self):
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("0 drift", out)

    def test_copy(self):
        self.claude.unlink()
        shutil.copy(self.root / "AGENTS.md", self.claude)
        self.assert_drift("CLAUDE.md is a file of its own")

    def test_broken_link(self):
        self.claude.unlink()
        self.claude.symlink_to("docs/AGENTS.md")
        self.assert_drift("CLAUDE.md links to docs/AGENTS.md")

    def test_no_rule_files(self):
        self.claude.unlink()
        (self.root / "AGENTS.md").unlink()
        self.assert_drift("AGENTS.md is missing")

    def test_new_clone_without_the_link_conforms(self):
        self.claude.unlink()
        self.assertEqual(self.check()[0], 0)

    def test_agents_that_git_ignores(self):
        (self.root / ".gitignore").write_text("CLAUDE.md\nAGENTS.md\n")
        self.assert_drift(r"git ignores AGENTS.md \(.gitignore:2\)")

    def test_claude_that_gitignore_does_not_name(self):
        (self.root / ".gitignore").write_text("bin/\n")
        self.assert_drift(".gitignore does not ignore CLAUDE.md")

    def test_tracked_claude_is_a_note(self):
        self.claude.unlink()
        self.claude.write_text("rules\n")
        subprocess.run(["git", "add", "-f", "CLAUDE.md"], cwd=self.root, check=True)
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"NOTE   git tracks CLAUDE.md")


class ConfigDenyPath(Target):
    def config_in(self, *dirs, core=(), pkg=()):
        (self.root / "config").rmdir()
        for name in dirs:
            (self.root / name).mkdir(parents=True)
            (self.root / name / "config.go").write_text("package config\n")
        (self.root / ".golangci.yaml").write_text(lint_config(core, pkg))

    def test_root_config_denied(self):
        self.config_in("config", core=["config"], pkg=["config"])
        self.assertEqual(self.check()[0], 0)

    def test_config_elsewhere_denied(self):
        both = ["cmd/api/config", "cmd/consumer/config"]
        self.config_in(*both, core=both, pkg=both)
        self.assertEqual(self.check()[0], 0, self.check()[1])

    def test_template_path_left_in_a_repo_with_config_elsewhere(self):
        self.config_in("cmd/api/config", core=["config"], pkg=["config"])
        self.assert_drift("rule core does not deny demo.test/fees/cmd/api/config")
        self.assert_drift("rule core denies demo.test/fees/config, which is no package here")

    def test_one_of_two_configs_missing(self):
        both = ["cmd/api/config", "cmd/consumer/config"]
        self.config_in(*both, core=both[:1], pkg=both)
        self.assert_drift("rule core does not deny demo.test/fees/cmd/consumer/config")

    def test_only_the_pkg_rule_is_wrong(self):
        self.config_in("cmd/api/config", core=["cmd/api/config"], pkg=["config"])
        self.assert_drift("rule pkg does not deny demo.test/fees/cmd/api/config")

    def test_a_denied_parent_covers_its_config(self):
        self.config_in("cmd/api/config", core=["cmd"], pkg=["cmd"])
        self.assertEqual(self.check()[0], 0, self.check()[1])

    def test_old_contract_without_the_rules(self):
        self.config_in("config")
        (self.root / ".golangci.yaml").write_text("demo.test/fees/internal\n")
        self.assert_drift("rule core does not deny demo.test/fees/config")

    def test_config_under_pkg_is_denied_in_core_only(self):
        self.config_in("pkg/config", core=["pkg/config"])
        self.assertEqual(self.check()[0], 0, self.check()[1])

    def test_no_config_at_all(self):
        self.config_in(core=["config"], pkg=["config"])
        self.assert_drift("missing blueprint dir config/")

    def test_a_copied_template_is_not_a_config_of_this_repo(self):
        self.config_in("config", ".kiro/skills/x/template/config", core=["config"], pkg=["config"])
        self.assertEqual(self.check()[0], 0, self.check()[1])


if __name__ == "__main__":
    unittest.main()
