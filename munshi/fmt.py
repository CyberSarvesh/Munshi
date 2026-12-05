"""Number formatting helpers."""


def inr(n: float) -> str:
    """Indian digit grouping: 367000 -> '3,67,000'."""
    n = round(n)
    s = str(abs(n))
    if len(s) > 3:
        head, tail, groups = s[:-3], s[-3:], []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return ("-" if n < 0 else "") + s
