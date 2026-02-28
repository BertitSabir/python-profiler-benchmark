# Local Profiling Guide

## The workflow

Profiling without a workflow wastes time. Always follow this loop:

```
1. measure baseline        → know how slow it actually is
2. form a hypothesis       → guess where the bottleneck is
3. profile                 → confirm or disprove the guess
4. change one thing        → fix the suspected hotspot
5. measure again           → did it actually improve?
6. repeat
```

Never skip step 1. Never optimize before you have a number to beat.

---

## Which tool to reach for

### You have no idea where the slowness is → start with scalene

Scalene gives you the most information in one shot: CPU time and memory allocation,
at the line level, with low enough overhead to be practical locally.

```bash
python -m scalene run -o profiles/scalene.json run_workloads.py
python -m scalene view profiles/scalene.json --cli   # terminal output
python -m scalene view profiles/scalene.json          # browser (richer)
```

Look for lines with high `% CPU` or high `% mem`. Those are your candidates.

### You know which function is slow → use cProfile + drill down

Once you have a suspect function, cProfile tells you exactly how many times it was
called and where time goes within the call tree.

```bash
python -m cProfile -s cumulative run_workloads.py 2>&1 | head -30
```

`-s cumulative` sorts by cumulative time (time including callees) — best for finding
which entry point is expensive. Switch to `-s tottime` to find which function body
itself is the bottleneck (excluding callees).

To focus on one function, use `line_profiler` (see below).

### You know which function is slow and want line-level detail → line_profiler

```bash
uv add line-profiler
```

Decorate the suspect function:
```python
@profile   # no import needed — kernprof injects it
def my_slow_function():
    ...
```

Run:
```bash
kernprof -l -v run_workloads.py
```

Output shows time per line inside that function only — much less noise than cProfile.
Remove the `@profile` decorator when done.

### You want to see the call tree visually → py-spy flamegraph

```bash
py-spy record -o profiles/pyspy.svg -- python run_workloads.py
open profiles/pyspy.svg
```

Or speedscope format (interactive, better for exploration):
```bash
py-spy record -f speedscope -o profiles/pyspy.json -- python run_workloads.py
# open profiles/pyspy.json at speedscope.app
```

The flamegraph immediately shows the widest bars — those are your hotspots.
Good when you have a general idea of the problem area but want to see the full
call tree at once.

### You suspect memory leaks or excessive allocation → scalene or tracemalloc

Scalene (full mode, not cpu-only) shows per-line allocation:
```bash
python -m scalene run -o profiles/scalene.json run_workloads.py
```

For leak hunting specifically, use stdlib tracemalloc — no extra install:
```python
import tracemalloc

tracemalloc.start()
# ... run the suspect code ...
snapshot = tracemalloc.take_snapshot()
for stat in snapshot.statistics("lineno")[:10]:
    print(stat)
```

---

## Practical session: finding a bottleneck step by step

### Step 1 — establish baseline

Before touching anything, time the code as-is:

```bash
hyperfine --warmup 2 --runs 10 'python run_workloads.py'
```

Write down the mean. This is your target to beat.

### Step 2 — get the first map with scalene

```bash
python -m scalene run -o profiles/scalene.json run_workloads.py
python -m scalene view profiles/scalene.json --cli
```

Scan the output top-to-bottom. The columns to focus on:

```
% CPU  % CPU  % mem  Line
 time  (own)
 48.3   48.3   0.0%  21: return fibonacci(n - 1) + fibonacci(n - 2)
 32.1    0.0  61.2%  55:     data = list(range(list_size))
```

- High `% CPU (own)` → the line itself is slow (tight loop, heavy computation)
- High `% CPU time` but low `% CPU (own)` → it's calling something expensive, look at the callee
- High `% mem` → large allocation here, potential target for reduction

### Step 3 — confirm with cProfile

If scalene points at a function, verify with cProfile:

```bash
python -m cProfile -s tottime run_workloads.py 2>&1 | head -20
```

Check `ncalls` — is the function called far more times than you expected?
Unexpected call counts often reveal algorithmic problems (e.g. recomputing inside a loop).

### Step 4 — drill with line_profiler if needed

If you need line-level timing within a specific function (scalene's line view wasn't
enough detail, or you want exact hit counts):

```bash
kernprof -l -v run_workloads.py
```

### Step 5 — fix one thing, measure again

Make the smallest possible change that addresses the hotspot. Then:

```bash
hyperfine --warmup 2 --runs 10 \
  -n before 'git stash && python run_workloads.py && git stash pop' \
  -n after  'python run_workloads.py'
```

Or simpler — just re-run hyperfine and compare to the baseline you wrote down in step 1.

---

## Reading cProfile output

```
ncalls  tottime  percall  cumtime  percall  filename:lineno(function)
500000    1.243    0.000    1.243    0.000  workloads.py:17(fibonacci)
    20    0.321    0.016    0.321    0.016  workloads.py:24(prime_sieve)
```

| Column | What it tells you |
|---|---|
| `ncalls` | was this called more times than expected? |
| `tottime` | time inside this function only — the actual cost of the function body |
| `cumtime` | total time including everything it called — the cost of using this function |
| `percall` (tottime) | average cost per call of the function body |

Sort strategies:
- `-s tottime` → find where CPU burns (best starting point)
- `-s cumulative` → find expensive entry points (good for tracing call chains)
- `-s ncalls` → find unexpectedly frequent calls

## Reading a flamegraph (py-spy SVG)

- **X-axis** = time (width proportional to % of samples)
- **Y-axis** = call depth (bottom = program entry, top = leaf function)
- **Wide bar near the top** = where time is actually spent → your target
- **Tall narrow tower** = deep call chain that is individually fast
- Click on a bar in the SVG to zoom into that subtree

## Reading scalene output

```
% CPU  % CPU  % mem  Line
 time  (own)
```

- `% CPU time` — share of all CPU samples where this line appeared anywhere in the stack
- `% CPU (own)` — share where this line was the *active* line (not in a callee)
- `% mem` — share of all memory allocations that happened at this line

If `% CPU time` >> `% CPU (own)`: the line calls something expensive — look at the callee.
If `% CPU time` ≈ `% CPU (own)`: the line itself is the bottleneck.

---

## Tips

**Profile with realistic data.**
Profiling with tiny inputs gives misleading results. Use the same data size you expect
in real usage. Our workload uses fibonacci(28), prime_sieve(50k) etc. for this reason.

**Run on a quiet machine.**
Close browsers, pause sync tools. Background activity inflates σ (standard deviation)
and can make a fast run look slow or vice versa.

**Don't trust a single run.**
Always use at least 5–10 runs. hyperfine does this automatically.

**Profile the hotspot, not the whole program.**
Once you have a suspect, isolate it in a small script and profile that. Less noise,
faster iteration.

**One change at a time.**
If you change two things and the code gets faster, you don't know which change helped.
