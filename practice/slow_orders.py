"""
Practice profiling script — slow order processor.

Contains 3 intentional performance issues to find and fix using scalene and cProfile.
Your goal: profile this script, identify the 3 bottlenecks, fix them one at a time,
and confirm each fix with hyperfine.

Usage
-----
Run as-is:
    python practice/slow_orders.py

Measure baseline:
    hyperfine --warmup 2 --runs 10 'python practice/slow_orders.py'

Profile with scalene:
    python -m scalene run -o profiles/practice_scalene.json practice/slow_orders.py
    python -m scalene view profiles/practice_scalene.json --cli

Confirm with cProfile:
    python -m cProfile -s tottime practice/slow_orders.py | head -20
"""

import random
import string


# ── data generation ───────────────────────────────────────────────────────────


def generate_orders(n: int) -> list[dict]:
    orders = []
    for i in range(n):
        orders.append(
            {
                "id": i,
                "customer": "".join(random.choices(string.ascii_lowercase, k=6)),
                "amount": random.uniform(10.0, 1000.0),
                "tags": [
                    random.choice(["urgent", "bulk", "new", "vip", "standard"])
                    for _ in range(random.randint(1, 5))
                ],
            }
        )
    return orders


# ── three slow functions — find the issues ────────────────────────────────────


def flag_vip_orders(orders: list[dict]) -> list[dict]:
    """Return orders whose customer appears more than once (repeat buyers)."""
    vip = []
    for order in orders:
        # count how many times this customer appears across all orders
        count = 0
        for other in orders:
            if other["customer"] == order["customer"]:
                count += 1
        if count > 1:
            vip.append(order)
    return vip


def most_common_tag(orders: list[dict]) -> str:
    """Return the most frequently used tag across all orders."""
    all_tags = []
    for order in orders:
        for tag in order["tags"]:
            all_tags.append(tag)

    best_tag = ""
    best_count = 0
    for candidate in all_tags:
        # count occurrences of this candidate by scanning the whole list
        count = len([t for t in all_tags if t == candidate])
        if count > best_count:
            best_count = count
            best_tag = candidate
    return best_tag


def build_tag_index(orders: list[dict]) -> dict[str, list[int]]:
    """Map each tag to the list of order IDs that carry it."""
    index: dict[str, list[int]] = {}
    for order in orders:
        for tag in order["tags"]:
            if tag not in index:
                index[tag] = []
            # concatenation creates a brand-new list every time
            index[tag] = index[tag] + [order["id"]]
    return index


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
