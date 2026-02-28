"""Run all workloads directly so scalene/cProfile can profile them without FastAPI noise."""

from workloads import (
    fibonacci,
    io_operations,
    matrix_multiply,
    memory_allocate,
    prime_sieve,
)

ITERATIONS = 5

for _ in range(ITERATIONS):
    fibonacci(28)
    prime_sieve(50_000)
    matrix_multiply(40)
    memory_allocate(6, 10_000)
    io_operations(40)
