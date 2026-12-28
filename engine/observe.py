"""Materialize the same-key intervention and a different-key negative control."""
from pathlib import Path
import argparse
import design
from seen_design import transform


def generate(files, hot):
    return {f: transform(body, hot) for f, body in files.items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", type=Path)
    args = cli.parse_args()
    for folder, hot in [("prior7", True), ("prior8", False)]:
        design.save(generate(design.matrix.build(), hot), args.target / folder)
