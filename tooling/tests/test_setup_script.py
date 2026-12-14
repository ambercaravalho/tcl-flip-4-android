from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "tooling/scripts"
sys.path.insert(0, str(SCRIPTS))

import t440w_install_lib as install_lib

# Stands in for python3: runs real Python for -c and stdin scripts, fakes
# "-m venv" by creating a marker tree, and succeeds for pip and edl except
# "pip show", so setup.sh sees no stale packages.
FAKE_PYTHON = f"""#!/bin/sh
case "$1" in
  -c|-) exec "{sys.executable}" "$@" ;;
esac
if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then
  mkdir -p "$3/bin"
  cp "$0" "$3/bin/python"
  touch "$3/pyvenv.cfg"
  exit 0
fi
if [ "$1" = "-m" ] && [ "$2" = "pip" ] && [ "$3" = "show" ]; then
  exit 1
fi
exit 0
"""


class SetupScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp(prefix="t440w-setup-"))
        self.addCleanup(shutil.rmtree, self.temp)
        self.data_home = self.temp / "data"
        self.fake_python = self.temp / "fake-python"
        self.fake_python.write_text(FAKE_PYTHON, encoding="utf-8")
        self.fake_python.chmod(0o755)

    def make_repo(self, parent: Path) -> Path:
        repo = parent / "tcl-flip-4-android"
        scripts = repo / "tooling/scripts"
        scripts.mkdir(parents=True)
        for name in ("setup.sh", "t440w_install_lib.py"):
            shutil.copy2(SCRIPTS / name, scripts / name)
        for name in ("requirements.txt", "requirements-optional.txt"):
            shutil.copy2(REPO_ROOT / name, repo / name)
        return repo

    def run_setup(self, repo: Path, choice: str | None) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.temp / "home"),
            "XDG_DATA_HOME": str(self.data_home),
        }
        if choice is not None:
            env["T440W_EXTERNAL_VENV"] = choice
        return subprocess.run(
            ["bash", str(repo / "tooling/scripts/setup.sh"), str(self.fake_python)],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def test_local_repo_keeps_venv_in_repo(self) -> None:
        repo = self.make_repo(self.temp / "src")
        result = self.run_setup(repo, None)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("cloud-synced", result.stderr)
        venv = repo / ".venv"
        self.assertTrue(venv.is_dir() and not venv.is_symlink())
        self.assertTrue((venv / "pyvenv.cfg").is_file())

    def test_cloud_repo_links_external_venv(self) -> None:
        repo = self.make_repo(self.temp / "Library/CloudStorage/Dropbox")
        (repo / ".venv/bin").mkdir(parents=True)
        (repo / ".venv/pyvenv.cfg").touch()
        result = self.run_setup(repo, "yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("cloud-synced folder", result.stderr)
        expected = install_lib.external_venv_dir(
            repo, {"XDG_DATA_HOME": str(self.data_home)}
        )
        venv = repo / ".venv"
        self.assertTrue(venv.is_symlink())
        self.assertEqual(Path(os.readlink(venv)), expected)
        self.assertTrue((expected / "pyvenv.cfg").is_file())

        rerun = self.run_setup(repo, None)
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertIn(".venv links to", rerun.stdout)
        self.assertEqual(Path(os.readlink(venv)), expected)

    def test_cloud_repo_without_answer_keeps_venv_in_repo(self) -> None:
        repo = self.make_repo(self.temp / "Library/CloudStorage/Dropbox")
        result = self.run_setup(repo, None)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("cloud-synced folder", result.stderr)
        venv = repo / ".venv"
        self.assertTrue(venv.is_dir() and not venv.is_symlink())

    def test_cloud_repo_refuses_to_replace_non_venv(self) -> None:
        repo = self.make_repo(self.temp / "Library/CloudStorage/Dropbox")
        (repo / ".venv").mkdir()
        (repo / ".venv/notes.txt").write_text("keep", encoding="utf-8")
        result = self.run_setup(repo, "yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a virtualenv", result.stderr)
        self.assertTrue((repo / ".venv/notes.txt").is_file())


class ExternalVenvDirTests(unittest.TestCase):
    def test_uses_absolute_xdg_data_home(self) -> None:
        path = install_lib.external_venv_dir(Path("/r"), {"XDG_DATA_HOME": "/d"})
        self.assertEqual(path.parent, Path("/d/t440w-android"))
        self.assertTrue(path.name.startswith("venv-"))

    def test_ignores_relative_xdg_data_home(self) -> None:
        path = install_lib.external_venv_dir(
            Path("/r"), {"XDG_DATA_HOME": "rel", "HOME": "/h"}
        )
        self.assertEqual(path.parent, Path("/h/.local/share/t440w-android"))

    def test_differs_per_clone(self) -> None:
        env = {"XDG_DATA_HOME": "/d"}
        self.assertNotEqual(
            install_lib.external_venv_dir(Path("/a"), env),
            install_lib.external_venv_dir(Path("/b"), env),
        )


if __name__ == "__main__":
    unittest.main()
