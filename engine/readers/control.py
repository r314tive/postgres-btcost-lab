"""Check the same placement contrast with the original plan on both sides."""
from argparse import ArgumentParser
import csv
from itertools import product
import random

import prepare as p
import reader_stats as stats
from evidence import require


def read(folder, name):
    with (folder / "tables" / (name + ".csv")).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def observed(folder):
    blocks = []
    for row in read(folder, "blocks"):
        if row["stage"] not in p.TIMED:
            continue
        for key in ("rep", "arm", "pair", "wall_ns"):
            row[key] = int(row[key])
        blocks.append(row)
    return stats.collect(blocks)


def contrast(data, case, draw, test):
    ids = [2*i+j for i in draw for j in (0, 1)]
    def times(build, mode):
        a, b = [[data[case, build, mode, arm, i] for i in ids] for arm in (0, 1)]
        return stats.center(b), stats.center(a), stats.center(y-x for x, y in zip(a, b))

    def gap(build):
        return [x-y for x, y in zip(times(build, "one"), times(build, "even"))]

    return tuple(x-y for x, y in zip(gap("kpool"), gap(test)))


def estimate(folder, data, test):
    cases = stats.CASES
    draws = list(product(stats.PAIRS, repeat=3))
    cache = [[contrast(data, case, d, test) for d in draws] for case in cases]
    totals = [sum(col) for col in zip(*(row[draws.index(stats.PAIRS)] for row in cache))]
    rng = random.Random(stats.SEED)
    distribution = [[], [], []]
    for _ in range(stats.DRAWS):
        sample = [rng.choice(row) for row in cache]
        for values, col in zip(distribution, zip(*sample)):
            values.append(sum(col))

    scale = stats.SCALE * len(cases)
    result = [tuple(n / scale for n in (total, *stats.interval(values)))
              for total, values in zip(totals, distribution)]
    primary, = [r for r in read(folder, "placement")
                if r["baseline"] == "kpool" and r["build"] == test]
    require(result[0] == tuple(float(primary[k]) for k in ("d_us", "low_us", "high_us")),
            "different primary calculation")
    return result


def report():
    text = [
        "# What if I leave the original plan in place?", "",
        "I added this check after seeing the [first run](results.md).",
        "In each cluster I had timed two prepared statements on the same",
        "connections. A always used the original plan. B could switch.",
        "On kpool both statements used the original plan.", "",
        "I calculated how much more time the rule saved against kpool",
        "when one reader got all the calls on key 7. A positive value",
        "means a larger saving when the calls were concentrated.", "",
        "Each cell gives µs per completed call and a paired 95% interval.", "",
        "| Run | Rule | B | A | After subtracting A |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for name, folder in (("First", p.HERE), ("Repeat", p.HERE / "repeat")):
        data = observed(folder)
        for test in ("kfixed", "kplus"):
            cells = [f"{value:+.3f} ({lo:+.3f} to {hi:+.3f})"
                     for value, lo, hi in estimate(folder, data, test)]
            text.append(f"| {name} | {test} | " + " | ".join(cells) + " |")
    text.extend([
        "", "B repeats the [original comparison](protocol.md). In A neither",
        "build switches indexes. Any difference there has another cause.", "",
        "For the last column I subtracted A from B in each cluster before",
        "taking medians. That can give a different answer from subtracting",
        "the two columns. I used the same 2,500 draws of order pairs.",
        "The extra checks are exploratory.", "",
        "[First blocks](tables/blocks.csv) · [Repeat blocks](repeat/tables/blocks.csv)",
        "· [Calculation](control.py)", ""
    ])
    return "\n".join(text).encode()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    file = p.HERE / "control.md"
    content = report()
    if args.verify:
        require(file.read_bytes() == content, "regenerate control.md")
    else:
        file.write_bytes(content)
    print("Both runs and both rules match the original comparisons")
