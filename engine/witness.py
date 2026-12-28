"""Extract a replayable psql prefix from a trusted first-probe SQL cell.

Use a disposable cluster with trial.CONF. The result is already wrapped,
so feed it to psql -X -f directly. It is not input for trial.run().
"""
import re

import design
import trial


_END = "DEALLOCATE bt_probe;\nROLLBACK;\n"
_HOLD = "PREPARE TRANSACTION 'bt_hold';\n"
_RELEASE = design.matrix.RELEASE
_CASE = re.compile(r"^\\echo CASE (\w+)\n\\g\n", re.M)


def extract(source: bytes, key: str) -> bytes:
    """Keep the original execution order through the requested automatic plan."""
    if key not in ("hot", "cold"):
        raise ValueError("expected hot or cold")
    sql = source.decode("utf-8")
    if ("\\g /dev/null" in sql or "\\echo LAB " in sql or
            sql.count(_HOLD) != 1 or sql.count(_RELEASE) != 1):
        raise ValueError("expected one unwrapped first-probe cell")

    script = trial.wrap(sql)
    cases = list(_CASE.finditer(script))
    if (tuple(m[1] for m in cases) != trial.LABELS or
            script.count("\\echo CASE ") != len(cases) or
            not script.startswith(_END, cases[1].end())):
        raise ValueError("unexpected probe layout")
    first = script.index("PREPARE bt_probe(")
    release = script.index(_RELEASE)
    if not (script.index(_HOLD) < first < cases[0].start() and
            (script.index(_HOLD) < release < first or release >= cases[-1].end())):
        raise ValueError("unexpected transaction order")
    if (script.count("\\echo OBS ") > 1 or
            ("\\echo OBS " in script and "\\echo OBS prior\n" not in script[:first])):
        raise ValueError("unexpected observation")

    # The psql marker precedes the execution terminator. Keep both. A cold
    # witness must replay hot first because that read can change the pages.
    stop = cases[trial.LABELS.index(key)].end()
    prefix = script[:stop] + _END
    if release >= stop:
        prefix += _RELEASE
    return prefix.encode("utf-8")
