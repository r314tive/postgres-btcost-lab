"""Reproduce the order of addition in the Python 3.10 run."""
from contextlib import contextmanager


def ordered_sum(values):
    # Built-in sum on floats changed in Python 3.12. The low bits matter
    # when checking a fitted table or a saved CSV byte for byte.
    total = 0.0
    for value in values:
        total += value
    return total


@contextmanager
def fit_arithmetic():
    # Keep both timed source files intact. Resolve sum locally in those
    # two modules for offline replay only. Leave builtins alone.
    import measured
    import linear
    modules = (measured, linear)
    saved = {m: m.sum for m in modules if hasattr(m, 'sum')}
    try:
        for module in modules:
            module.sum = ordered_sum
        yield
    finally:
        for module in modules:
            if module in saved:
                module.sum = saved[module]
            else:
                del module.sum
