"""Standalone workload runner for hyperfine profiler benchmarking.

Runs all workloads once and exits — hyperfine wraps this script with each profiler:

    hyperfine \\
      -n baseline  'python run_workloads.py' \\
      -n cprofile  'python -m cProfile run_workloads.py' \\
      -n scalene   'python -m scalene --outfile /dev/null -- run_workloads.py' \\
      -n py-spy    'py-spy record --output /dev/null -- python run_workloads.py'

To save a speedscope profile (note the required '--' before python):

    py-spy record -f speedscope -r 10 -o profiles/pyspy.json -- python run_workloads.py
"""

from workloads import (
    fibonacci,
    io_operations,
    matrix_multiply,
    memory_allocate,
    prime_sieve,
)


ITERATIONS = 20

print("started..")
for _ in range(ITERATIONS):
    fibonacci(28)
    prime_sieve(50_000)
    matrix_multiply(40)
    memory_allocate(6, 10_000)
    io_operations(40)
print("finished..")
