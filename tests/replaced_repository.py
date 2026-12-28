"""Test a running daemon with a repository replaced at the same path.

Run after building: python3 tests/replaced_repository.py usrbin/gitstatusd
"""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

binary = Path(sys.argv[1]).resolve()
with TemporaryDirectory(prefix="gitstatus-test-") as fixture:
    root = Path(fixture).resolve()
    repo = root / "repo"
    environment = dict(os.environ, GIT_CONFIG_NOSYSTEM="1",
                       GIT_CONFIG_GLOBAL=os.devnull,
                       GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                       GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], env=environment)
    repo.mkdir()
    git("init", "-q", "--initial-branch=main")
    for name in ("one", "two", "three"):
        (repo / name).write_text(name)
    git("add", ".")
    git("-c", "commit.gpgsign=false", "commit", "-qm", "Initial")
    with subprocess.Popen(
        [str(binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=environment
    ) as daemon:
        def query(name):
            daemon.stdin.write(f"{name}\x1f{repo}\x1e".encode())
            daemon.stdin.flush()
            data = bytearray()
            while True:
                byte = daemon.stdout.read(1)
                if byte == b"\x1e":
                    break
                if not byte:
                    raise RuntimeError(f"gitstatusd exited before answering {name}")
                data.extend(byte)
            fields = data.decode().split("\x1f")
            assert fields[:2] == [name, "1"], fields
            # The daemon reports index size, staged, unstaged, and untracked counts.
            status = tuple(map(int, (fields[9], fields[10], fields[11], fields[13])))
            print(name, status)
            return status
        assert query("old") == (3, 0, 0, 0)
        repo.rename(root / "repo-old")
        repo.mkdir()
        git("init", "-q", "--initial-branch=main")
        (repo / "four").write_text("four")
        assert git("status", "--short") == b"?? four\n"
        assert query("replacement") == (0, 0, 0, 1)
        git("add", "four")
        assert query("staged") == (1, 1, 0, 0)
        assert query("repeat") == (1, 1, 0, 0)
        daemon.stdin.close()
