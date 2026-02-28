"""FastAPI app for profiler benchmarking.

Endpoints exercise CPU, memory, and I/O workloads so that cProfile,
py-spy, and scalene all have interesting code to profile.

Usage
-----
Normal server (baseline):
    python main.py

With cProfile enabled (measures deterministic profiling overhead):
    python main.py --with-cprofile

The flag enables a global cProfile.Profile that wraps the entire
uvicorn run.  Stats are printed to stderr on exit and can also be
fetched live via GET /profiler/stats.
"""

import argparse
import cProfile
import io as _io
import pstats
import sys

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from workloads import (
    fibonacci,
    io_operations,
    matrix_multiply,
    memory_allocate,
    prime_sieve,
)

app = FastAPI(title="Profiler Benchmark App")

# Populated at startup when --with-cprofile is passed.
_cprofile: cProfile.Profile | None = None


# ── health ────────────────────────────────────────────────────────────────────


@app.get("/health")
def health():
    return {"status": "ok"}


# ── CPU endpoints ─────────────────────────────────────────────────────────────


@app.get("/cpu/fibonacci")
def cpu_fibonacci(n: int = 28):
    """Recursive Fibonacci — stresses function-call dispatch."""
    return {"n": n, "result": fibonacci(n)}


@app.get("/cpu/primes")
def cpu_primes(limit: int = 50_000):
    """Sieve of Eratosthenes — stresses integer loops and slice ops."""
    primes = prime_sieve(limit)
    return {"limit": limit, "count": len(primes)}


@app.get("/cpu/matrix")
def cpu_matrix(size: int = 40):
    """Naive O(n³) matrix multiply — stresses nested-loop arithmetic."""
    return {"size": size, "result": matrix_multiply(size)}


# ── Memory endpoint ───────────────────────────────────────────────────────────


@app.get("/memory")
def memory(num_lists: int = 6, list_size: int = 10_000):
    """Large list allocation + sort + reduce — stresses the heap."""
    return memory_allocate(num_lists, list_size)


# ── I/O endpoint ──────────────────────────────────────────────────────────────


@app.get("/io")
def io_endpoint(count: int = 40):
    """Repeated file write + read — stresses filesystem I/O."""
    return io_operations(count)


# ── Mixed endpoint ────────────────────────────────────────────────────────────


@app.get("/mixed")
def mixed():
    """Combination of CPU, memory, and I/O — realistic workload."""
    fib = fibonacci(26)
    primes = prime_sieve(30_000)
    mem = memory_allocate(4, 5_000)
    io_res = io_operations(20)
    return {
        "fibonacci": fib,
        "prime_count": len(primes),
        "memory_checksum": mem["checksum"],
        "io_bytes": io_res["total_bytes"],
    }


# ── Profiler introspection ────────────────────────────────────────────────────


@app.get("/profiler/stats")
def profiler_stats():
    """Return live cProfile stats (only available with --with-cprofile)."""
    if _cprofile is None:
        return {"enabled": False, "message": "Start server with --with-cprofile."}

    _cprofile.disable()
    buf = _io.StringIO()
    pstats.Stats(_cprofile, stream=buf).sort_stats("cumulative").print_stats(25)
    _cprofile.enable()
    return JSONResponse({"enabled": True, "stats": buf.getvalue()})


# ── Entry point ───────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--with-cprofile",
        action="store_true",
        help="Wrap the server run with cProfile (measures deterministic profiling overhead).",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.with_cprofile:
        global _cprofile
        _cprofile = cProfile.Profile()
        _cprofile.enable()
        print(
            "[cProfile] Profiling ENABLED — stats will print on exit.", file=sys.stderr
        )

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")

    if _cprofile:
        _cprofile.disable()
        print("\n[cProfile] Top 30 functions by cumulative time:\n", file=sys.stderr)
        pstats.Stats(_cprofile, stream=sys.stderr).sort_stats("cumulative").print_stats(
            30
        )


if __name__ == "__main__":
    main()
