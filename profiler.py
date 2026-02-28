"""
Profiling decorators for targeted function-level profiling.

Two tools, two decorators:

  @cprofile_fn   →  wraps a function with cProfile
                    gives: call counts, tottime, cumtime per function
                    works standalone, no extra tool needed

  @scalene_fn    →  marks a function as a scalene focus region
                    gives: Python% / Native% / memory per LINE
                    only activates when running under: scalene run script.py

Usage in your tariff engine
---------------------------
    from profiler import cprofile_fn, scalene_fn

    @cprofile_fn(top=15, save_to="profiles/compute_nodes.txt")
    def compute_nodes(graph):
        ...

    @scalene_fn
    def build_edge_matrix(nodes):
        ...

Then run:
    # cProfile (works immediately, no extra steps):
    python tariff_engine.py

    # scalene (run the whole script under scalene):
    python -m scalene run -o profiles/tariff.json tariff_engine.py
    python -m scalene view profiles/tariff.json --cli --reduced
"""

import cProfile
import functools
import io
import os
import pstats
from collections.abc import Callable

PROFILES_DIR = "profiles"


# ── cProfile decorator ────────────────────────────────────────────────────────


def cprofile_fn(
    top: int = 20,
    sort_by: str = "cumulative",
    save_to: str | None = None,
    print_stats: bool = True,
):
    """
    Profile a single function with cProfile every time it is called.

    Parameters
    ----------
    top       : how many functions to show in the report (default 20)
    sort_by   : 'cumulative' (total incl. callees) | 'tottime' (own time only)
    save_to   : path to save the text report; defaults to profiles/<func_name>.txt
    print_stats: also print the report to stdout (default True)

    Example
    -------
    @cprofile_fn(top=15, save_to="profiles/compute_nodes.txt")
    def compute_nodes(graph):
        ...
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            pr = cProfile.Profile()
            pr.enable()
            result = func(*args, **kwargs)
            pr.disable()

            # Build text report
            buf = io.StringIO()
            pstats.Stats(pr, stream=buf).sort_stats(sort_by).print_stats(top)
            report = buf.getvalue()

            header = (
                f"# cProfile report — {func.__qualname__}\n"
                f"# sort: {sort_by}  |  showing top {top} functions\n\n"
            )

            if print_stats:
                print(f"\n── cProfile: {func.__qualname__} ──")
                print(report)

            # Save to file
            path = save_to or os.path.join(
                PROFILES_DIR, f"cprofile_{func.__name__}.txt"
            )
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(header + report)
            print(f"[cProfile] report saved → {path}")

            return result

        return wrapper

    return decorator


# ── scalene focus decorator ───────────────────────────────────────────────────
# Scalene v2.1.4+ injects `profile` into builtins at runtime — no import.
# Outside scalene, `profile` is undefined, so we provide a no-op fallback.

try:
    scalene_fn = profile  # type: ignore[name-defined]  # injected by scalene at runtime
except NameError:

    def scalene_fn(func: Callable) -> Callable:  # type: ignore[misc]
        """No-op when not running under `scalene run`."""
        return func
