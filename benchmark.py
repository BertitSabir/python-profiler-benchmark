"""Benchmark the latency overhead of cProfile, py-spy, and scalene.

How it works
------------
The script starts the FastAPI server as a subprocess in different modes,
sends a fixed number of HTTP requests to every endpoint, records latency,
and prints a comparison table.

Modes
-----
  all       (default) Runs baseline + cProfile automatically, then prints
            instructions for py-spy and scalene (which need a running server).

  baseline  Starts server with no profiler, benchmarks it.

  cprofile  Starts server with --with-cprofile, benchmarks it.

  external  Connects to an already-running server (use for py-spy / scalene).

Examples
--------
# Full auto benchmark (baseline + cProfile):
    python benchmark.py

# Measure py-spy overhead:
    # Terminal 1 — start server:
    python main.py
    # Terminal 2 — attach py-spy:
    py-spy record -o profiles/pyspy.svg --pid $(pgrep -f 'main.py') --duration 60
    # Terminal 3 — run benchmark against it:
    python benchmark.py --mode external

# Measure scalene overhead:
    # Terminal 1 — start server under scalene (saves to scalene-profile.json by default):
    python -m scalene run -o profiles/scalene.json -- main.py
    # Terminal 2:
    python benchmark.py --mode external
    # View existing profile in browser:
    python -m scalene view profiles/scalene.json
    # View as standalone HTML file (no browser needed):
    python -m scalene view profiles/scalene.json --standalone
    # View in terminal only:
    python -m scalene view profiles/scalene.json --cli
"""

import argparse
import json
import os
import statistics
import subprocess
import sys
import time

import httpx

HOST = "127.0.0.1"
PORT = 8000
BASE_URL = f"http://{HOST}:{PORT}"
PROFILES_DIR = "profiles"

DEFAULT_WARMUP = 5
DEFAULT_REQUESTS = 20

# (display_name, url_path)
ENDPOINTS: list[tuple[str, str]] = [
    ("fibonacci(28)", "/cpu/fibonacci?n=28"),
    ("primes(50k)", "/cpu/primes?limit=50000"),
    ("matrix(40)", "/cpu/matrix?size=40"),
    ("memory(6×10k)", "/memory?num_lists=6&list_size=10000"),
    ("io(40 files)", "/io?count=40"),
    ("mixed", "/mixed"),
]


# ── server helpers ────────────────────────────────────────────────────────────


def start_server(extra_args: list[str]) -> subprocess.Popen:
    cmd = [sys.executable, "main.py"] + extra_args
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def stop_server(proc: subprocess.Popen) -> bytes:
    proc.terminate()
    try:
        _, stderr = proc.communicate(timeout=8)
        return stderr or b""
    except subprocess.TimeoutExpired:
        proc.kill()
        return b""


def wait_for_server(timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            httpx.get(f"{BASE_URL}/health", timeout=1.0)
            return True
        except Exception:
            time.sleep(0.25)
    return False


# ── benchmark logic ───────────────────────────────────────────────────────────


def run_requests(
    client: httpx.Client,
    n_warmup: int = DEFAULT_WARMUP,
    n_timed: int = DEFAULT_REQUESTS,
) -> dict[str, list[float]]:
    """Warmup then time each endpoint, returning latencies in milliseconds."""
    # Warmup
    for _, url in ENDPOINTS:
        for _ in range(n_warmup):
            try:
                client.get(f"{BASE_URL}{url}", timeout=60.0)
            except Exception:
                pass

    # Timed runs
    results: dict[str, list[float]] = {}
    for name, url in ENDPOINTS:
        times: list[float] = []
        for _ in range(n_timed):
            t0 = time.perf_counter()
            try:
                client.get(f"{BASE_URL}{url}", timeout=60.0)
            except Exception:
                continue
            times.append((time.perf_counter() - t0) * 1_000)
        results[name] = times
    return results


def fetch_cprofile_stats(client: httpx.Client) -> str | None:
    try:
        resp = client.get(f"{BASE_URL}/profiler/stats", timeout=10.0)
        data = resp.json()
        if data.get("enabled"):
            return data.get("stats", "")
    except Exception:
        pass
    return None


# ── display ───────────────────────────────────────────────────────────────────

COL = 18
SEP = "=" * 70


def _pct(data: list[float], p: float) -> float:
    if not data:
        return 0.0
    s = sorted(data)
    return s[min(int(len(s) * p / 100), len(s) - 1)]


def print_results(label: str, results: dict[str, list[float]]) -> None:
    print(f"\n{SEP}")
    print(f"  {label}")
    print(SEP)
    hdr = f"{'Endpoint':<{COL}}  {'Mean':>8}  {'Median':>8}  {'P95':>8}  {'P99':>8}  {'RPS':>7}"
    print(hdr)
    print("-" * len(hdr))
    for name, times in results.items():
        if not times:
            continue
        mean = statistics.mean(times)
        med = statistics.median(times)
        p95 = _pct(times, 95)
        p99 = _pct(times, 99)
        rps = 1_000 / mean if mean else 0
        print(
            f"{name:<{COL}}  {mean:>7.1f}ms  {med:>7.1f}ms"
            f"  {p95:>7.1f}ms  {p99:>7.1f}ms  {rps:>6.1f}"
        )


def print_overhead(
    baseline: dict[str, list[float]],
    others: dict[str, dict[str, list[float]]],
) -> None:
    print(f"\n{SEP}")
    print("  OVERHEAD vs BASELINE  (positive = slower, negative = faster)")
    print(SEP)
    labels = list(others.keys())
    hdr = f"{'Endpoint':<{COL}}" + "".join(f"  {lbl:>17}" for lbl in labels)
    print(hdr)
    print("-" * len(hdr))
    for name, base_times in baseline.items():
        base_mean = statistics.mean(base_times) if base_times else 0
        row = f"{name:<{COL}}"
        for lbl in labels:
            prof_times = others[lbl].get(name, [])
            if not prof_times or not base_mean:
                row += f"  {'n/a':>16}"
            else:
                overhead = (statistics.mean(prof_times) / base_mean - 1) * 100
                row += f"  {overhead:>+15.1f}%"
        print(row)


# ── result persistence ────────────────────────────────────────────────────────

BASELINE_FILE = os.path.join(PROFILES_DIR, "baseline.json")


def save_results(label: str, results: dict[str, list[float]]) -> None:
    os.makedirs(PROFILES_DIR, exist_ok=True)
    path = os.path.join(PROFILES_DIR, f"{label.replace(' ', '_')}.json")
    with open(path, "w") as fh:
        json.dump(results, fh, indent=2)
    print(f"  Results saved → {path}")


def load_baseline() -> dict[str, list[float]] | None:
    if not os.path.exists(BASELINE_FILE):
        return None
    with open(BASELINE_FILE) as fh:
        return json.load(fh)


# ── benchmark runners ─────────────────────────────────────────────────────────


def bench_internal(
    label: str,
    server_args: list[str],
    n_warmup: int,
    n_timed: int,
) -> dict[str, list[float]]:
    print(f"\n▸ [{label}] Starting server…")
    proc = start_server(server_args)

    if not wait_for_server():
        stderr = stop_server(proc)
        print("  ERROR: server did not start within timeout.")
        if stderr:
            print("  Server stderr:\n" + stderr.decode(errors="replace"))
        return {}

    print(
        f"  Server ready. Running {n_warmup} warmup + {n_timed} timed requests per endpoint…"
    )
    with httpx.Client(timeout=60.0) as client:
        results = run_requests(client, n_warmup, n_timed)

        # Save cProfile stats if available
        if "--with-cprofile" in server_args:
            stats = fetch_cprofile_stats(client)
            if stats:
                os.makedirs(PROFILES_DIR, exist_ok=True)
                path = os.path.join(PROFILES_DIR, "cprofile_stats.txt")
                with open(path, "w") as fh:
                    fh.write(stats)
                print(f"  cProfile stats saved → {path}")

    stop_server(proc)
    return results


def bench_external(n_warmup: int, n_timed: int) -> tuple[str, dict[str, list[float]]]:
    """Connect to an already-running server, benchmark it, and compare to saved baseline."""
    print(f"\n▸ Connecting to existing server at {BASE_URL}…")
    if not wait_for_server(timeout=5.0):
        print("  ERROR: no server found. Start one first.")
        return "", {}

    label = (
        input("  Label for this run (e.g. 'py-spy', 'scalene'): ").strip() or "external"
    )

    print(f"  Server detected. Running {n_warmup} warmup + {n_timed} timed requests…")
    with httpx.Client(timeout=60.0) as client:
        results = run_requests(client, n_warmup, n_timed)

    save_results(label, results)
    print_results(label, results)

    baseline = load_baseline()
    if baseline:
        print_overhead(baseline, {label: results})
    else:
        print(
            f"\n  ⚠  No baseline found at {BASELINE_FILE}.\n"
            "  Run `python benchmark.py --mode baseline` first to enable overhead comparison."
        )

    return label, results


# ── main ──────────────────────────────────────────────────────────────────────

_EXTERNAL_INSTRUCTIONS = f"""
{SEP}
  EXTERNAL PROFILERS — manual steps
{SEP}

To benchmark py-spy overhead:
  Terminal A  →  python main.py
  Terminal B  →  py-spy record -o {PROFILES_DIR}/pyspy.svg \\
                     --pid $(pgrep -f 'main.py') --duration 90
               (macOS may require: sudo py-spy record …)
  Terminal C  →  python benchmark.py --mode external

To benchmark scalene overhead:
  Terminal A  →  python -m scalene run -o {PROFILES_DIR}/scalene.json -- main.py
  Terminal B  →  python benchmark.py --mode external

To view the scalene profile afterwards:
  Browser     →  python -m scalene view {PROFILES_DIR}/scalene.json
  HTML file   →  python -m scalene view {PROFILES_DIR}/scalene.json --standalone
  Terminal    →  python -m scalene view {PROFILES_DIR}/scalene.json --cli
"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--mode",
        choices=["baseline", "cprofile", "external", "all"],
        default="all",
        help="Which benchmark variant to run (default: all)",
    )
    parser.add_argument(
        "--requests",
        type=int,
        default=DEFAULT_REQUESTS,
        metavar="N",
        help=f"Timed requests per endpoint (default: {DEFAULT_REQUESTS})",
    )
    parser.add_argument(
        "--warmup",
        type=int,
        default=DEFAULT_WARMUP,
        metavar="N",
        help=f"Warmup requests per endpoint (default: {DEFAULT_WARMUP})",
    )
    args = parser.parse_args()

    os.makedirs(PROFILES_DIR, exist_ok=True)

    all_results: dict[str, dict[str, list[float]]] = {}

    if args.mode in ("baseline", "all"):
        r = bench_internal("Baseline — no profiler", [], args.warmup, args.requests)
        if r:
            all_results["Baseline"] = r
            print_results("Baseline — no profiler", r)
            save_results("baseline", r)

    if args.mode in ("cprofile", "all"):
        r = bench_internal("cProfile", ["--with-cprofile"], args.warmup, args.requests)
        if r:
            all_results["cProfile"] = r
            print_results("cProfile", r)
            if args.mode == "cprofile":
                baseline = load_baseline()
                if baseline:
                    print_overhead(baseline, {"cProfile": r})
                else:
                    print(
                        f"\n  ⚠  No baseline found at {BASELINE_FILE}.\n"
                        "  Run `python benchmark.py --mode baseline` first."
                    )

    if args.mode == "external":
        label, r = bench_external(args.warmup, args.requests)
        if r:
            all_results[label] = r

    # Overhead comparison table
    if "Baseline" in all_results and len(all_results) > 1:
        others = {k: v for k, v in all_results.items() if k != "Baseline"}
        print_overhead(all_results["Baseline"], others)

    if args.mode == "all":
        print(_EXTERNAL_INSTRUCTIONS)

    print()


if __name__ == "__main__":
    main()
