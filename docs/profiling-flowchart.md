# Profiling Flowchart

> Render with any Mermaid-compatible viewer (GitHub, VS Code + Mermaid Preview extension).

```mermaid
flowchart TD
    START([Code is slow]) --> BASELINE

    BASELINE["Measure baseline\nhyperfine --warmup 2 --runs 10 'python script.py'"]
    BASELINE --> ASYNC{Is the code\nasync / FastAPI?}

    ASYNC -- Yes --> PYINSTRUMENT
    ASYNC -- No  --> SCALENE

    SCALENE["scalene — get the first map\npython -m scalene run -o profiles/scalene.json script.py\npython -m scalene view profiles/scalene.json --cli"]
    SCALENE --> SCALENE_READ{"High % CPU (own)?\nHigh % mem?"}

    SCALENE_READ -- "High % CPU (own)\n→ line itself is slow" --> CPROFILE
    SCALENE_READ -- "High % CPU time\nbut low % CPU (own)\n→ callee is slow"  --> CPROFILE
    SCALENE_READ -- "High % mem\n→ allocation issue"    --> FIX

    CPROFILE["cProfile — confirm & count\npython -m cProfile -s tottime script.py | head -20\n\nHigh ncalls? → called too often (algorithm issue)\nHigh tottime? → function body is slow\nHigh cumtime? → something it calls is slow"]
    CPROFILE --> FIX

    PYINSTRUMENT["pyinstrument — async-aware map\npython -m pyinstrument -o profiles/pyinstrument.txt script.py\n\nShows real time per function\ncollapsing the event loop frames"]
    PYINSTRUMENT --> FIX

    FIX["Fix ONE thing"]
    FIX --> MEASURE["Measure again\nhyperfine --warmup 2 --runs 10 'python script.py'"]
    MEASURE --> BETTER{Faster than\nbaseline?}

    BETTER -- "Yes — fast enough" --> DONE([Done])
    BETTER -- "Yes — but not enough" --> SCALENE
    BETTER -- No --> SCALENE
```

---

## When to use each tool

| Tool | Use when |
|---|---|
| **scalene** | you don't know where the problem is — always start here |
| **cProfile** | scalene found a suspect function and you need call counts / call tree |
| **pyinstrument** | the code is async (FastAPI endpoints, event loop, await-heavy) |
