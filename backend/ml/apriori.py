"""Pair-wise Apriori (support, confidence, lift). Own implementation, so no mlxtend needed; says so in the Model Card."""
from collections import Counter
from itertools import combinations


def apriori_pairs(baskets: list[list[str]], min_support: float = 0.05, min_conf: float = 0.4) -> list[dict]:
    n = len(baskets)
    single = Counter(i for b in baskets for i in set(b))
    frequent = {i for i, c in single.items() if c / n >= min_support}
    pair_counts = Counter()
    for b in baskets:
        for p in combinations(sorted(set(b) & frequent), 2):
            pair_counts[p] += 1
    rules = []
    for (a, b), c in pair_counts.items():
        support = c / n
        if support < min_support:
            continue
        for x, y in ((a, b), (b, a)):
            conf = c / single[x]
            lift = conf / (single[y] / n)
            if conf >= min_conf:
                rules.append({"if": x, "then": y, "support": round(support, 3),
                              "confidence": round(conf, 3), "lift": round(lift, 2)})
    return sorted(rules, key=lambda r: (-r["lift"], -r["confidence"]))
