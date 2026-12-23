"""The game's processes, on real processes."""

import subprocess
import sys

from virage.tree import ProcessTree

# Starts a child and ends, as an engine that starts itself again does. The child ends when
# the test closes its input.
LAUNCHER = (
    "import subprocess, sys; "
    "print(subprocess.Popen([sys.executable, '-c', 'input()']).pid, flush=True)"
)


def start(code):
    return subprocess.Popen(
        [sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )


def test_a_child_that_outlives_its_parent_is_still_the_game():
    with start(LAUNCHER) as game, start("input()") as other:
        tree = ProcessTree(game.pid)
        child = int(game.stdout.readline())
        game.wait(timeout=10)
        assert {game.pid, child} <= tree.pids()
        assert other.pid not in tree.pids()


def test_a_child_from_before_the_tree_is_found_by_its_parent():
    with start(LAUNCHER + "; input()") as game:
        child = int(game.stdout.readline())
        assert child in ProcessTree(game.pid).pids()


def test_a_process_older_than_its_parent_is_not_the_game(monkeypatch):
    with start("input()") as older, start("input()") as game:
        # Windows gave the game the id of the older process's parent.
        monkeypatch.setattr(ProcessTree, "processes", lambda self: [(older.pid, game.pid)])
        assert older.pid not in ProcessTree(game.pid).pids()
