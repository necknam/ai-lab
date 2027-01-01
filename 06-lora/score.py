"""결과를 읽고 채점한다.  python score.py"""
import json
from pathlib import Path

import numpy as np

from data import LABELS, SEEDS, SIZES, exam_rows

RESULTS = Path(__file__).parent / "results"
LAST = f"lora_{SIZES[-1]}"
COMPARE = [(LAST, "big_prompt"), (LAST, "big_few"), (LAST, "small_prompt"), (f"{LAST}_4bit", LAST),
           ("big_few", "big_prompt")]


def read(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []


def append(path, row):
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def done(path):
    return {(r["method"], r["seed"]) for r in read(path)}


def macro_f1(truth, pred, w=None):
    """주제별 F1의 평균. 답하지 못한 것(-1)은 틀린 것으로 센다. w는 다시 뽑힌 횟수."""
    w = np.ones(len(truth)) if w is None else w
    out = []
    for k in range(len(LABELS)):
        hit = w[(truth == k) & (pred == k)].sum()
        out.append(2 * hit / max(w[truth == k].sum() + w[pred == k].sum(), 1))
    return float(np.mean(out))


def mean_f1(truth, preds, w=None):
    """학습을 여러 번 한 방법은 각 점수의 평균."""
    return float(np.mean([macro_f1(truth, p, w) for p in preds]))


def interval(values):
    return [round(float(v), 4) for v in np.percentile(values, [2.5, 97.5])]


def summarize(draws=2000):
    rows = exam_rows()
    truth = np.array([r[2] for r in rows])
    local, api = read(RESULTS / "local.jsonl"), read(RESULTS / "api.jsonl")
    preds, info = {}, {}
    for r in local:
        preds.setdefault(r["method"], {})[r["seed"]] = np.array(r["pred"])
        info.setdefault(r["method"], []).append({k: v for k, v in r.items() if k not in ("method", "pred")})
    for m in ("big_prompt", "big_few"):
        got = {r["guid"]: r for r in api if r["method"] == m}
        if len(got) < len(rows):
            print(f"{m}: {len(got)}/{len(rows)}건이라 뺍니다")
            continue
        preds[m] = {0: np.array([got[r[0]]["pred"] for r in rows])}
        info[m] = {"usd": round(sum(r["usd"] for r in got.values()), 4),
                   "median_ms": float(np.median([r["ms"] for r in got.values()])),
                   "invalid": sum(r["pred"] < 0 for r in got.values()),
                   "models": sorted({r["model"] for r in got.values()})}
    preds = {m: [p[s] for s in sorted(p)] for m, p in preds.items()}
    rng = np.random.default_rng(0)
    weights = [np.bincount(rng.integers(0, len(rows), len(rows)), minlength=len(rows)) for _ in range(draws)]
    boot = {m: np.array([mean_f1(truth, p, w) for w in weights]) for m, p in preds.items()}
    out = {"test": len(rows), "test_labels": {n: int((truth == k).sum()) for k, n in enumerate(LABELS)},
           "methods": {m: {"runs": len(p), "macro_f1": round(mean_f1(truth, p), 4), "ci95": interval(boot[m]),
                           "each_run": [round(macro_f1(truth, x), 4) for x in p],
                           "accuracy": round(float(np.mean([(x == truth).mean() for x in p])), 4),
                           "f1_by_label": {n: round(float(np.mean([
                               2 * ((truth == k) & (x == k)).sum() / max((truth == k).sum() + (x == k).sum(), 1)
                               for x in p])), 3) for k, n in enumerate(LABELS)},
                           "info": info[m]} for m, p in preds.items()},
           "differences": {f"{a} - {b}": {"diff": round(mean_f1(truth, preds[a]) - mean_f1(truth, preds[b]), 4),
                                          "ci95": interval(boot[a] - boot[b])}
                           for a, b in COMPARE if a in preds and b in preds}}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    (RESULTS / "summary.json").write_text(text + "\n", "utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    summarize()
