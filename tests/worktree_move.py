"""Test a running daemon after moving a linked git worktree.

Run after building: python3 tests/worktree_move.py usrbin/gitstatusd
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
    environment = dict(
        os.environ,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_AUTHOR_NAME="Test",
        GIT_AUTHOR_EMAIL="test@example.invalid",
        GIT_COMMITTER_NAME="Test",
        GIT_COMMITTER_EMAIL="test@example.invalid",
    )

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], env=environment
        )

    repo.mkdir()
    git("init", "-q", "--initial-branch=main")
    (repo / "file").write_text("file")
    git("add", "file")
    git("-c", "commit.gpgsign=false", "commit", "-qm", "Initial")
    old = root / "wt"
    new = root / "wt-moved"
    git("worktree", "add", "-q", str(old), "-b", "topic")
    with subprocess.Popen(
        [str(binary), "-s", "-1", "-u", "-1", "-c", "-1", "-d", "-1"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=environment,
    ) as daemon:

        def query(name, directory):
            daemon.stdin.write(f"{name}\x1f{directory}\x1e".encode())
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
            print(name, fields[1:5])
            return fields

        fields = query("old", old)
        assert fields[1] == "1", fields
        assert fields[2] == str(old), fields
        assert fields[4] == "topic", fields
        git("worktree", "move", str(old), str(new))
        fields = query("moved", new)
        assert fields[1] == "1", fields
        assert fields[2] == str(new), fields
        assert fields[4] == "topic", fields
        daemon.stdin.close()
