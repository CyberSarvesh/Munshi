"""Intent accuracy on a labelled reply set, with SIE and with the offline fallback.

    python -m munshi.eval_intents              # both runs, per-intent precision / recall, confusion matrix
    python -m munshi.eval_intents --errors     # also list every reply that was read wrongly
    python -m munshi.eval_intents --json       # machine-readable

It scores `negotiator.classify_reply`, the function the pipeline really calls. That includes the safety rule
that reads grief and illness words as hardship before any model runs, so the numbers are end to end.
Labels are by what the debtor mainly asks Munshi to do. A message that promises payment AND asks for more
goods is `new_order`, because the Credit Gate has to act on it.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path

from . import events, sie
from .agents import negotiator
from .schemas import Intent

DATA = Path(__file__).resolve().parents[1] / "data" / "replies_labelled.csv"
INTENTS = [i.value for i in Intent if i is not Intent.OTHER]


def load(path: Path = DATA) -> list[tuple[str, str, str]]:
    """[(text, intent, language)]"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [(r["text"].strip(), r["intent"].strip(), r["language"].strip()) for r in csv.DictReader(f)]


@contextmanager
def offline():
    """Run with the local stand-ins instead of SIE."""
    prev = sie._sie
    sie._sie = lambda: None
    try:
        yield
    finally:
        sie._sie = prev


def metrics(gold: list[str], pred: list[str], languages: list[str] | None = None) -> dict:
    n = len(gold)
    conf: dict[str, Counter] = defaultdict(Counter)
    for g, p in zip(gold, pred):
        conf[g][p] += 1
    per = {}
    for k in INTENTS:
        tp = conf[k][k]
        fp = sum(conf[g][k] for g in INTENTS if g != k)
        fn = sum(c for p, c in conf[k].items() if p != k)
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        per[k] = {"precision": pr, "recall": rc, "f1": (2 * pr * rc / (pr + rc)) if pr + rc else 0.0,
                  "support": tp + fn}
    out = {"n": n, "accuracy": sum(g == p for g, p in zip(gold, pred)) / n if n else 0.0,
           "per_intent": per, "confusion": {g: dict(conf[g]) for g in INTENTS}}
    if languages:
        by: dict[str, list[bool]] = defaultdict(list)
        for g, p, lang in zip(gold, pred, languages):
            by[lang].append(g == p)
        out["by_language"] = {k: sum(v) / len(v) for k, v in sorted(by.items())}
    return out


def predict(texts: list[str]) -> list[str]:
    with events.muted():
        return [negotiator.classify_reply(t).value for t in texts]


def evaluate(rows: list[tuple[str, str, str]]) -> dict:
    """{'offline': result, 'sie': result or None, 'sie_note': why not}"""
    texts, gold, langs = [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]
    out: dict = {"rows": len(rows)}
    with offline():
        pred = predict(texts)
    out["offline"] = {**metrics(gold, pred, langs), "pred": pred}
    out["sie"], out["sie_note"] = None, ""
    if not sie.is_live():
        out["sie_note"] = "SIE is not configured or not reachable (set SIE_BASE_URL and SIE_API_KEY in .env)"
        return out
    pred = predict(texts)
    if not sie.is_live():                                # it fell over part-way: those numbers are not SIE's
        out["sie_note"] = "SIE stopped answering during the run, so its numbers are not reported"
        return out
    out["sie"] = {**metrics(gold, pred, langs), "pred": pred}
    return out


# ---------------------------------------------------------------- printing
def _table(title: str, r: dict) -> str:
    L = [f"{title}: accuracy {r['accuracy']:.1%} on {r['n']} replies", "",
         f"  {'intent':<17}{'precision':>10}{'recall':>9}{'f1':>7}{'n':>5}"]
    for k in INTENTS:
        p = r["per_intent"][k]
        L.append(f"  {k:<17}{p['precision']:>10.0%}{p['recall']:>9.0%}{p['f1']:>7.2f}{p['support']:>5}")
    L += ["", "  by language: " + "  ".join(f"{k} {v:.0%}" for k, v in r.get("by_language", {}).items()), ""]
    cols = INTENTS + [Intent.OTHER.value]           # "other" = Munshi could not tell: nothing is acted on
    L.append("  confusion (rows = true intent, columns = what Munshi read)")
    L.append("  " + " " * 17 + "".join(f"{k[:5]:>7}" for k in cols))
    for g in INTENTS:
        L.append(f"  {g:<17}" + "".join(f"{r['confusion'][g].get(p, 0) or '.':>7}" for p in cols))
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--errors", action="store_true", help="list every misread reply")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--file", type=Path, default=DATA)
    a = ap.parse_args(argv)
    rows = load(a.file)
    res = evaluate(rows)
    if a.json:
        slim = {k: ({kk: vv for kk, vv in v.items() if kk != "pred"} if isinstance(v, dict) else v)
                for k, v in res.items()}
        print(json.dumps(slim, ensure_ascii=False, indent=2))
        return 0
    print(f"{res['rows']} labelled replies, 7 intents, Hinglish / Hindi / Marathi / Tamil / English\n")
    if res["sie"]:
        print(_table("With SIE", res["sie"]), "\n")
    else:
        print(f"With SIE: not run. {res['sie_note']}\n")
    print(_table("Offline fallback", res["offline"]))
    if a.errors:
        for name in ("sie", "offline"):
            if res[name]:
                print(f"\nMisread with {name}:")
                for (t, g, _), p in zip(rows, res[name]["pred"]):
                    if g != p:
                        print(f"  [{g} -> {p}] {t}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
