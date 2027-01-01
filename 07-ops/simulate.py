"""다시 학습하는 규칙 네 가지를 2026년 1~6월에 하루씩 되감아 비교하고, 자료 검사를 시험한다.

  python simulate.py            # 전체. 학습한 모델의 예측을 cache/에 두어 멈춰도 이어서 한다
  python simulate.py --summary  # 표만 다시 계산
"""
import argparse
import json

import numpy as np
import pandas as pd

from pipeline import END, HERE, START, TEST, check, predict, profile, score, should_retrain, table, train
from features import usable

DATA, RESULTS, CACHE = HERE / "data", HERE / "results", HERE / "cache"
COMPARE = [("drift", "never"), ("drift", "monthly"), ("drift", "weekly"), ("weekly", "never")]


def read():
    rows = pd.read_parquet(DATA / "demand.parquet")
    weather = pd.read_csv(DATA / "weather.csv", parse_dates=["time"])
    return rows[rows["date"].between(START, END)], weather


class Models:
    """학습 시점이 같으면 규칙이 달라도 같은 모델이다. 한 번만 학습하고 남은 모든 날의 예측을 저장한다."""

    def __init__(self, y, f):
        self.y, self.f = y, f
        CACHE.mkdir(exist_ok=True)

    def get(self, until):
        path = CACHE / f"trained_{until}.npz"
        if not path.exists():
            model = train(self.y, self.f, until)
            p = np.stack([predict(model, self.f, d) for d in range(until, self.y.shape[1])], axis=1).astype("float32")
            np.savez(path, p=p, seconds=model["seconds"], rows=model["rows"])
            print("학습", until, model["rows"], model["seconds"], "초", flush=True)
        return np.load(path)


def replay(rule, y, ok, days, models):
    """하루씩 나아간다. d째 날 새벽에는 d-1째 날까지만 안다."""
    first = days.get_loc(pd.Timestamp(TEST))
    trained, history, log = first, [], []
    current = models.get(first)
    for d in range(first, len(days)):
        since = d - trained
        again = {"never": False, "monthly": days[d].day == 1, "weekly": since == 7,
                 "drift": should_retrain(history, since)}[rule] and since > 0
        if again:
            trained, current = d, models.get(d)
        s = score(y[:, d], current["p"][:, d - trained], ok[:, d])
        history.append(s)
        log.append({"date": f"{days[d]:%Y-%m-%d}", "rule": rule, "retrained": bool(again),
                    "train_seconds": float(current["seconds"]) if again else 0.0, **s})
    return log


def rmse(t):
    return float(np.sqrt(t["se"].sum() / t["n"].sum()))


def difference(t, new, old, draws=5000):
    """RMSE 차이(new - old). 가까운 날끼리 닮아서 한 주씩 다시 뽑는다."""
    week = (pd.to_datetime(t["date"]) - pd.Timestamp(TEST)).dt.days // 7
    s = t.assign(week=week).pivot_table(index="week", columns="rule", values=["se", "n"], aggfunc="sum")
    se, n = s["se"][[new, old]].to_numpy(), s["n"][new].to_numpy()
    value = lambda i: float(np.subtract(*np.sqrt(se[i].sum(axis=0) / n[i].sum())))  # noqa: E731
    rng = np.random.default_rng(0)
    b = [value(rng.integers(0, len(n), len(n))) for _ in range(draws)]
    return {"diff": round(value(np.arange(len(n))), 4), "ci95": [round(v, 4) for v in np.percentile(b, [2.5, 97.5])]}


def faults(rows):
    """실제 하루치에 고장을 일부러 넣어 검사가 잡는지 본다. 고장을 넣지 않은 날에 울리는 거짓 경보도 센다."""
    by_day = {d: r for d, r in rows.groupby("date")}
    days = [d for d in by_day if d >= pd.Timestamp(TEST)]
    rng = np.random.default_rng(20270101)

    def racks(r):  # 2025년 2월 파일처럼 대여 건수 자리에 거치대 수가 들어 있는 경우
        s = r["station"].unique()
        n = dict(zip(s, rng.integers(5, 31, len(s))))
        return pd.DataFrame([(a, h, n[a]) for a in s for h in range(24)], columns=["station", "hour", "count"])

    kinds = {"하루치가 통째로 없음": lambda r: r.iloc[:0],
             "오후 자료가 없음": lambda r: r[r["hour"] < 12],
             "같은 줄이 두 번 들어옴": lambda r: pd.concat([r, r]),
             "건수가 두 배로 합쳐짐": lambda r: r.assign(count=r["count"] * 2),
             "건수 대신 거치대 수가 들어옴": racks,
             "대여소 30%가 빠짐": lambda r: r[~r["station"].isin(
                 rng.choice(r["station"].unique(), int(r["station"].nunique() * 0.3), replace=False))]}
    caught, false_alarms = dict.fromkeys(kinds, 0), []
    for d in days:
        recent = [profile(by_day[d - pd.Timedelta(days=k)]) for k in range(1, 29) if d - pd.Timedelta(days=k) in by_day]
        problems = check(by_day[d], recent)
        if problems:
            false_alarms.append([f"{d:%Y-%m-%d}", problems])
        for name, broken in kinds.items():
            caught[name] += bool(check(broken(by_day[d]), recent))
    return {"days": len(days), "caught": caught, "false_alarms": false_alarms}


def summarize(t, fault):
    out = {"days": int(t["date"].nunique()), "rules": {}, "rmse_difference": {}, "data_check": fault}
    for rule, g in t.groupby("rule", sort=False):
        month = g["date"].str[:7]
        out["rules"][rule] = {
            "rmse": round(rmse(g), 4), "bias": round(g["predicted"].sum() / g["actual"].sum() - 1, 4),
            "retrained": int(g["retrained"].sum()), "train_minutes": round(g["train_seconds"].sum() / 60, 1),
            "retrained_on": g.loc[g["retrained"], "date"].tolist(),
            "rmse_by_month": {m: round(rmse(x), 3) for m, x in g.groupby(month)},
            "bias_by_month": {m: round(x["predicted"].sum() / x["actual"].sum() - 1, 3) for m, x in g.groupby(month)}}
    out["rmse_difference"] = {f"{a} - {b}": difference(t, a, b) for a, b in COMPARE}
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--summary", action="store_true")
    a = a.parse_args()
    RESULTS.mkdir(exist_ok=True)
    rows, weather = read()
    if not a.summary:
        y, f, days, _ = table(rows, weather, END)
        ok, models = usable(y, f), Models(y, f)
        log = [r for rule in ("never", "monthly", "drift", "weekly") for r in replay(rule, y, ok, days, models)]
        pd.DataFrame(log).to_csv(RESULTS / "daily.csv", index=False)
    out = summarize(pd.read_csv(RESULTS / "daily.csv"), faults(rows))
    (RESULTS / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("끝. results/summary.json")


if __name__ == "__main__":
    main()
