# Profiler Mechanisms Explained

## What is a profiler trying to do?

You have a Python program running. You want to answer: **"which parts of my code are eating up time?"**

The challenge: you can't just look at the code, you need to *observe it while it runs*. Profilers are observers. Different profilers observe in different ways.

---

## Analogy: watching a chef cook

Imagine a chef (your program) working in a kitchen. You want to know what they spend most of their time on. You have two basic strategies:

---

### Strategy 1: Follow them everywhere (tracing)

You walk behind the chef and write down every single action:
- 10:00:01 — started chopping onions
- 10:00:03 — stopped chopping onions
- 10:00:03 — started boiling water
- ...

**You get perfect, complete data.** But you're constantly in their way, slowing them down. This is `cProfile` and `pyinstrument`.

Python has a built-in "door bell" called `sys.setprofile`. Every time your code enters or exits a function, Python rings this bell. cProfile registers a listener on that bell and writes down the timestamp each time. For recursive fibonacci, that bell rings 10 million times — hence 3x slowdown.

---

### Strategy 2: Glance at them periodically (sampling)

Instead of following the chef, you set a timer. Every 10 milliseconds, you look up and note what the chef is doing **right now**:
- 10:00:00 — chopping onions
- 10:00:10 — chopping onions
- 10:00:20 — boiling water
- ...

After an hour you count: "onions appeared in 60% of my glances, water in 20%". You conclude: **chopping onions takes ~60% of the time.**

You were never in their way. This is `py-spy` and `scalene` (CPU part).

The "timer" is an OS signal — a message the operating system sends to a process on a schedule. py-spy sends this signal from a completely separate process, so the chef doesn't even know they're being watched.

**The trade-off:** if the chef does something very fast (grabs a knife for 1ms), you might never catch it in a glance. It's an approximation.

---

### Why pyinstrument is a hybrid (and why it hurt here)

pyinstrument uses the door bell (like cProfile) so it *does* hear every function call. But instead of writing everything down, it only does a full "glance" periodically. So it has:
- The cost of the doorbell ringing on every function call ← same as cProfile
- Plus the cost of the periodic glance on top

For recursive fibonacci, the doorbell rings 10 million times regardless. That's why pyinstrument ended up *slower* than cProfile on this workload. Its advantage only shows when function calls are infrequent (like async code that mostly waits).

---

### The memory part of Scalene

Scalene also watches memory. For this, it replaces Python's **shopping bag** (the memory allocator — the thing that hands out memory when your code creates a list or a string). Every time your code asks for memory, scalene's custom bag intercepts it and makes a note. This is why `--cpu-only` is faster: it skips replacing the shopping bag.

---

## Summary in one picture

```
Your code runs...

cProfile / pyinstrument:
  function called → DING → profiler wakes up → writes note → back to code
  function called → DING → profiler wakes up → writes note → back to code
  (10 million times)

py-spy / scalene (CPU):
  [separate process watches from outside]
  tick... glance → "fibonacci" → note
  tick... glance → "prime_sieve" → note
  (200 times over 700ms at 100/sec)
  [your code never paused]

scalene (memory):
  code asks for memory → custom allocator intercepts → note → hands memory back
  (once per allocation, not per function call)
```

That's the whole difference. **Who pays the cost of observation, and how often.**

---

## Benchmark results (ITERATIONS=20, MacBook Pro, Python 3.13)

| Profiler | Time | vs baseline | Mechanism |
|---|---|---|---|
| baseline | 694ms | 1.00x | — |
| py-spy | 738ms | 1.05x | OS signals, external process |
| scalene (cpu-only) | 1031ms | 1.49x | SIGPROF/SIGVTALRM signals |
| scalene (full) | 1115ms | 1.61x | signals + allocator hook |
| cProfile | 2204ms | 3.17x | `sys.setprofile`, every call |
| pyinstrument | 2552ms | 3.68x | `sys.setprofile` + stack walk |

---

## Quick decision guide

```
Need exact call counts?          → cProfile
Profiling in production?         → py-spy
Suspect memory allocations?      → scalene (full)
Want line-level attribution?     → scalene
Minimal overhead, any workload?  → py-spy
Profiling async/FastAPI code?    → pyinstrument
```
