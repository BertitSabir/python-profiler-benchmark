# Benchmarking Profiler Overhead with hyperfine

## What is hyperfine?

hyperfine is a CLI benchmarking tool that runs a shell command many times, measures
wall-clock time for each run, and produces statistical summaries (mean, stddev, min,
max, median). It also compares multiple commands side-by-side with a relative speed
ratio.

Install:
```bash
brew install hyperfine
```

---

## Core idea

hyperfine benchmarks **commands that start, do work, and exit**. Each run is a fresh
process. This makes it a natural fit for comparing profilers: each profiler wraps the
same script invocation, and hyperfine measures total wall-clock time including profiler
startup and teardown.

---

## The workload script

Instead of benchmarking the FastAPI server (a long-running process), we benchmark a
standalone script that runs all workloads and exits. hyperfine wraps it with each
profiler.

`run_workloads.py` runs `ITERATIONS` loops of: fibonacci(28), prime_sieve(50k),
matrix_multiply(40), memory_allocate(6×10k), io_operations(40).

**ITERATIONS matters:** profilers have fixed startup/teardown costs. If the workload
is too short, startup dominates and overhead appears artificially high. Set ITERATIONS
high enough that the workload runs for at least ~500ms unprofilied.

---

## Commands

### Baseline + cProfile + scalene (no root needed)

```bash
hyperfine \
  --warmup 2 --runs 10 \
  --export-json profiles/hyperfine.json \
  -n baseline             'python run_workloads.py' \
  -n cprofile             'python -m cProfile run_workloads.py' \
  -n 'scalene (full)'     'python -m scalene run -o /tmp/scalene_bench.json run_workloads.py' \
  -n 'scalene (cpu-only)' 'python -m scalene run --cpu-only -o /tmp/scalene_bench.json run_workloads.py' \
  -n pyinstrument         'python -m pyinstrument -o /tmp/pyinstrument.txt run_workloads.py'
```

### py-spy (requires root on macOS)

py-spy runs in a separate process and needs elevated permissions to inspect another
process's memory on macOS. Run it in its own hyperfine invocation so the other
commands are not affected by sudo.

```bash
sudo hyperfine \
  --warmup 2 --runs 10 \
  -n baseline 'python run_workloads.py' \
  -n py-spy   'py-spy record -o profiles/pyspy.json -- python run_workloads.py'
```

Note: use the absolute path to the venv Python if sudo strips your PATH:
```bash
sudo hyperfine \
  --warmup 2 --runs 10 \
  -n baseline 'python run_workloads.py' \
  -n py-spy   'py-spy record -o profiles/pyspy.json -- /path/to/.venv/bin/python run_workloads.py'
```

---

## Key flags

| Flag | Purpose |
|---|---|
| `--warmup N` | N un-timed runs before measurement starts (warms filesystem cache, Python bytecode cache) |
| `--runs N` | number of timed runs per command |
| `-n NAME` | label shown in output and export |
| `--export-json FILE` | save full results (all run times) for further analysis |
| `--export-markdown FILE` | save results as a markdown table |
| `--show-output` | print the command's stdout/stderr — useful for debugging failures |
| `-i` / `--ignore-failure` | continue even if a command exits with non-zero code |
| `-u ms` | show timing in milliseconds instead of seconds |

---

## Suppressing profiler output

Profilers write reports that clutter hyperfine's display. Discard them:

| Profiler | How to suppress output |
|---|---|
| cProfile | prints to stdout by default; add `2>/dev/null` if needed |
| scalene | `-o /tmp/scalene_bench.json` — write to a real file (scalene appends `.json`, so don't use `/dev/null`) |
| py-spy | `-o /tmp/pyspy.svg` — write to a real file |
| pyinstrument | `-o /tmp/pyinstrument.txt` — write to a real file |

---

## Reading the output

```
Benchmark 1: baseline
  Time (mean ± σ):     694.2 ms ±   7.3 ms
  Range (min … max):   685.0 ms … 707.1 ms    10 runs

Benchmark 2: cprofile
  Time (mean ± σ):      2.204 s ±  0.044 s
  Range (min … max):    2.170 s …  2.324 s    10 runs

Summary
  baseline ran
    3.17 ± 0.07 times faster than cprofile
```

| Field | Meaning |
|---|---|
| mean | average wall-clock time across all runs |
| σ (sigma) | standard deviation — how consistent the runs are |
| min…max | fastest and slowest single run |
| N.NNx faster | relative speed ratio in the Summary block |

A large σ relative to the mean (e.g. ±89ms on a 300ms mean) signals an unreliable
measurement — usually caused by the workload being too short relative to profiler
startup cost, or background system noise.

---

## Common pitfalls

**Workload too short.**
Fixed startup costs dominate. py-spy at ITERATIONS=5 showed ±89ms variance and 1.62x
overhead. At ITERATIONS=20 it dropped to ±9ms and 1.05x — the real number.
Rule of thumb: baseline should run for at least 500ms.

**sudo changes PATH.**
Under `sudo`, the shell's activated venv is not inherited. `python` may resolve to
system Python, causing import errors. Always use the absolute path to the venv
interpreter when running py-spy with sudo.

**Scalene's --outfile /dev/null doesn't work.**
Scalene appends `.json` to whatever path you pass, producing `/dev/null.json` which
is not writable. Use a real path like `/tmp/scalene_bench.json` instead.

**Mixing sudo and non-sudo in one hyperfine call.**
Running baseline under sudo skews results (different process environment). Keep py-spy
in a separate invocation.

---

## hyperfine vs benchmark.py

| | `benchmark.py` | hyperfine |
|---|---|---|
| Measures | HTTP request latency (in-process timer) | Wall-clock process time |
| Warmup | manual, configurable | built-in |
| Statistics | mean, median, P95, P99 | mean, stddev, min, max, median |
| Comparison | overhead % table | relative speed ratio |
| Best for | per-endpoint latency breakdown | quick profiler overhead comparison |
