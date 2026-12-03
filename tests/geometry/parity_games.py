"""Play the parity games and print one JSON line: a hash of every game record, and which geometry ran.

Run by test_parity.py in two subprocesses (pure and compiled) whose hashes must be equal.
"""
import hashlib
import json
import platform
import sys

from armada.geometry import compiled
from armada.seats.registry import make_seat
from armada.seats.runner import DEFAULT_RULESET, play

SEEDS = range(100, 104)
SCENARIO = "core_learn"


def main() -> None:
    digest = hashlib.sha256()
    for i, seed in enumerate(SEEDS):
        a = i % 2  # beginner's player index: it alternates sides
        seats = [None, None]
        seats[a] = make_seat("beginner", seed, a)
        seats[1 - a] = make_seat("habit", seed, 1 - a)
        digest.update(repr(play(DEFAULT_RULESET, SCENARIO, seats, seed)).encode())
    print(json.dumps({"hash": digest.hexdigest(), "compiled": compiled(), "machine": platform.machine(),
                      "python": sys.version}))


if __name__ == "__main__":
    main()
