"""Exercise the shipped scripts with an isolated home and no running agents."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKERS = ("codex", "claude", "opencode", "agy")


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="worker home ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1")
        self.skill = self.home / ".skills/delegation"
        self.bin = self.home / ".local/bin"

    def invoke(self, program, *args, check=True):
        return subprocess.run([program, *args], cwd=self.home, env=self.env, check=check,
                              capture_output=True, text=True, timeout=10)

    def test_install_and_remove_only_owned_links(self):
        for _ in range(2):
            self.invoke(ROOT / "scripts/install.sh", "--with-skill-links")
        self.assertEqual(self.skill.resolve(), ROOT)
        aliases = [self.home / d / "delegation" for d in
                   (".agents/skills", ".claude/skills", ".gemini/config/skills")]
        for alias in aliases:
            self.assertTrue(alias.samefile(ROOT))
        for worker in WORKERS:
            command = self.bin / f"{worker}-worker"
            self.assertTrue(command.samefile(ROOT / "bin" / command.name))
            self.invoke(command, "--help")

        aliases[0].unlink()
        aliases[0].symlink_to(self.home / "other")
        self.invoke(self.skill / "scripts/uninstall.sh")
        self.assertEqual(aliases[0].readlink(), self.home / "other")
        for path in [self.skill, *aliases[1:]]:
            self.assertFalse(path.is_symlink())
        self.assertEqual(list(self.bin.iterdir()), [])

    def test_install_conflict_leaves_home_unchanged(self):
        self.bin.mkdir(parents=True)
        foreign = self.bin / "agy-worker"
        foreign.write_text("existing")
        result = self.invoke(ROOT / "scripts/install.sh", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(foreign.read_text(), "existing")
        self.assertEqual(list(self.bin.iterdir()), [foreign])
        self.assertFalse(self.skill.is_symlink())

    def test_in_place_source_survives_uninstall_from_both_checkouts(self):
        for folder in ("scripts", "bin"):
            shutil.copytree(ROOT / folder, self.skill / folder)
        self.invoke(self.skill / "scripts/install.sh")
        self.invoke(ROOT / "scripts/uninstall.sh")
        self.assertTrue((self.bin / "codex-worker").samefile(self.skill / "bin/codex-worker"))
        self.invoke(self.skill / "scripts/uninstall.sh")
        self.assertTrue((self.skill / "bin/codex-worker").is_file())
        self.assertEqual(list(self.bin.iterdir()), [])
