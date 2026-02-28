# Solutions — slow_orders.py

---

## Issue 1 — `flag_vip_orders`: O(n²) inner loop

```python
# SLOW: scans all orders for every order → 2000 × 2000 = 4M comparisons
for order in orders:
    count = 0
    for other in orders:
        if other["customer"] == order["customer"]:
            count += 1
```

**What scalene shows:** high `% CPU (own)` on the inner loop line.
**What cProfile shows:** `flag_vip_orders` dominates `tottime`.

Fix: count all customers once with a dict, then filter in a single pass.

```python
from collections import Counter

def flag_vip_orders(orders):
    counts = Counter(o["customer"] for o in orders)
    return [o for o in orders if counts[o["customer"]] > 1]
```

---

## Issue 2 — `most_common_tag`: O(n²) repeated linear scan

```python
# SLOW: for every candidate tag, scans the entire list again
for candidate in all_tags:
    count = len([t for t in all_tags if t == candidate])
```

**What scalene shows:** high `% CPU (own)` on the list comprehension inside the loop.
**What cProfile shows:** `most_common_tag` has high `tottime`.

Fix: use `Counter` — one pass, O(n).

```python
from collections import Counter

def most_common_tag(orders):
    all_tags = [tag for order in orders for tag in order["tags"]]
    return Counter(all_tags).most_common(1)[0][0]
```

---

## Issue 3 — `build_tag_index`: list concatenation copies on every append

```python
# SLOW: creates a brand-new list object every iteration
index[tag] = index[tag] + [order["id"]]
```

**What scalene shows:** high `% mem` on the concatenation line.
**What cProfile shows:** many calls to list operations, high memory churn.

Fix: use `list.append()` which mutates in-place (amortised O(1)).

```python
def build_tag_index(orders):
    index = {}
    for order in orders:
        for tag in order["tags"]:
            if tag not in index:
                index[tag] = []
            index[tag].append(order["id"])   # no copy
    return index
```

Or use `defaultdict`:
```python
from collections import defaultdict

def build_tag_index(orders):
    index = defaultdict(list)
    for order in orders:
        for tag in order["tags"]:
            index[tag].append(order["id"])
    return dict(index)
```
