"""
Practice profiling script — fast order processor.

Fixed version of slow_orders.py — see that file for the original with bottlenecks.
Bottlenecks fixed:
1. flag_vip_orders: replaced O(n^2) counting with a single pass using Counter.
2. most_common_tag: replaced O(n^2) counting with a single pass using Counter.
3. build_tag_index: replaced O(n*m) appending with a defaultdict for efficient indexing.

Usage
-----
Run as-is:
    python practice/fast_orders.py

Measure baseline improvement:
    hyperfine --warmup 2 --runs 10 'python practice/fast_orders.py'

Profile with scalene to confirm fixes: (it runs very fast no detectable bottlenecks should appear)
    python -m scalene run -o profiles/practice_scalene.json practice/fast_orders.py
    python -m scalene view profiles/practice_scalene.json --cli

Confirm with cProfile that no bottlenecks remain: -> the 3 function does not appear in the top 20 functions by tottime
    python -m cProfile -s tottime practice/fast_orders.py | head -20
"""

from collections import Counter, defaultdict

import random
import secrets


# ── data generation ───────────────────────────────────────────────────────────


def generate_orders(n: int) -> list[dict]:
    orders = []
    for i in range(n):
        orders.append(
            {
                "id": i,
                "customer": secrets.choice(["Alice", "Bob", "Charlie", "Diana", "Eve"]),
                "amount": secrets.SystemRandom().uniform(10.0, 1000.0),
                "tags": [
                    secrets.choice(["urgent", "bulk", "new", "vip", "standard"])
                    for _ in range(secrets.randbelow(5) + 1)
                ],
            }
        )
    return orders


# ── three slow functions — find the issues ────────────────────────────────────


def flag_vip_orders(orders: list[dict]) -> list[dict]:
    """Return orders whose customer appears more than once (repeat buyers)."""
    counts = Counter(order["customer"] for order in orders)
    return [order for order in orders if counts[order["customer"]] > 1]


def most_common_tag(orders: list[dict]) -> str:
    counts = Counter(tag for order in orders for tag in order["tags"])
    return counts.most_common(1)[0][0]


def build_tag_index(orders: list[dict]) -> dict[str, list[int]]:
    """Map each tag to the list of order IDs that carry it."""
    index = defaultdict(list)
    for order in orders:
        for tag in order["tags"]:
            index[tag].append(order["id"])
    return dict(index)


# ── main ──────────────────────────────────────────────────────────────────────


def main() -> None:
    random.seed(0)
    orders = generate_orders(2_000)

    vip = flag_vip_orders(orders)
    tag = most_common_tag(orders)
    index = build_tag_index(orders)

    print(f"VIP orders     : {len(vip)}")
    print(f"Most common tag: {tag}")
    print(f"Tags indexed   : {len(index)}")


if __name__ == "__main__":
    main()
