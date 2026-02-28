"""Workload functions used by the FastAPI benchmark endpoints.

Each function is designed to exercise a different resource:
  - fibonacci / prime_sieve / matrix_multiply  → CPU (function calls, loops)
  - memory_allocate                             → heap allocation + GC pressure
  - io_operations                               → filesystem I/O
"""

import math
import os
import tempfile


# ── CPU workloads ─────────────────────────────────────────────────────────────


def fibonacci(n: int) -> int:
    """Recursive Fibonacci — no memoization, maximises function-call overhead."""
    if n <= 1:
        return n
    return fibonacci(n - 1) + fibonacci(n - 2)


def prime_sieve(limit: int) -> list[int]:
    """Sieve of Eratosthenes — tests integer loop and slice-assignment speed."""
    sieve = bytearray([1]) * (limit + 1)
    sieve[0] = sieve[1] = 0
    for i in range(2, int(math.isqrt(limit)) + 1):
        if sieve[i]:
            step = len(sieve[i * i :: i])
            sieve[i * i :: i] = bytearray(step)  # zero out multiples
    return [i for i, p in enumerate(sieve) if p]


def matrix_multiply(size: int) -> float:
    """Naive O(n³) matrix multiplication in pure Python."""
    a = [[float(i + j) for j in range(size)] for i in range(size)]
    b = [[float(i * j + 1) for j in range(size)] for i in range(size)]
    c = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for k in range(size):
            a_ik = a[i][k]
            for j in range(size):
                c[i][j] += a_ik * b[k][j]
    return c[size - 1][size - 1]


# ── Memory workload ───────────────────────────────────────────────────────────


def memory_allocate(num_lists: int, list_size: int) -> dict:
    """Allocate, sort, and reduce multiple large lists to stress the heap."""
    total = 0
    for _ in range(num_lists):
        data = list(range(list_size))
        data.sort(reverse=True)
        total += sum(data[: list_size // 2])
    return {"num_lists": num_lists, "list_size": list_size, "checksum": total}


# ── I/O workload ──────────────────────────────────────────────────────────────


def io_operations(count: int) -> dict:
    """Write then read `count` small files inside a temporary directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        total_bytes = 0
        for i in range(count):
            path = os.path.join(tmpdir, f"file_{i}.txt")
            payload = f"record-{i}: " + "X" * 512 + "\n"
            with open(path, "w") as fh:
                fh.write(payload)
            with open(path, "r") as fh:
                total_bytes += len(fh.read())
    return {"file_count": count, "total_bytes": total_bytes}
