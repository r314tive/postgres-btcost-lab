"""Repeat old programs byte for byte using compact and the recorded project controls."""
import fixtures
from fixtures import design
from pathlib import Path
import proxy
import sys


def stretch():
    return dict(fixtures.hold(), **proxy.collision())


if __name__=="__main__":
    design.save(fixtures.controls(),Path(sys.argv[1])/"confirm")
    design.save(stretch(),Path(sys.argv[1])/"stretch")
