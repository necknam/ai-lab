"""기준선 세 개와 LightGBM을 2026년 1~6월에 달마다 비교한다."""
import argparse
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from features import GROUPS, build, grid, usable

HERE = Path(__file__).parent
START, TEST, END = "2024-07-01", "2026-01-01", "2026-06-30"
STATIONS, SEED, ROUNDS = 500, 20261229, 400
PARAMS = {"objective": "poisson", "learning_rate": 0.05, "num_leaves": 127, "min_data_in_leaf": 200,
          "feature_fraction": 0.8, "seed": SEED, "deterministic": True, "force_row_wise": True, "verbose": -1}
MODELS = {"model": (), **{f"no_{g}": (g,) for g in GROUPS}}
BASELINES = {"last_week": "lag7", "week4": "week4", "last_year": "lag364"}
COMPARE = [("model", "last_week"), ("model", "week4"), ("last_year", "week4")] + [(f"no_{g}", "model") for g in GROUPS]


def choose(rows, n=STATIONS, seed=SEED):
    """시험 기간을 보지 않고 고른다: 2025년 7~12월에 매달 기록이 있는 대여소 중 무작위."""
    r = rows[(rows["date"] >= "2025-07-01") & (rows["date"] < TEST)]
    months = r.groupby("station")["date"].agg(lambda d: d.dt.month.nunique())
    ok = np.sort(months[months == 6].index.to_numpy())
    return np.sort(np.random.default_rng(seed).choice(ok, min(n, len(ok)), replace=False))


def predict(y, f, days, params=PARAMS, rounds=ROUNDS, log=print):
    """시험 달마다 그 전날까지로 다시 학습한다."""
    # 세 기준선을 같은 칸에서 비교하려고, 채점할 칸에는 작년 값도 있어야 한다.
    ok, scored = usable(y, f), usable(y, f) & ~np.isnan(f["lag364"])
    out = {m: f[c].copy() for m, c in BASELINES.items()}
    out |= {m: np.full_like(y, np.nan) for m in MODELS}
    for month in pd.period_range(TEST, days[-1], freq="M"):
        past = np.asarray(days < month.start_time)
        now = np.asarray((days >= month.start_time) & (days <= month.end_time))
        train, test = ok & past[None, :, None], scored & now[None, :, None]
        # 대여소의 평소 수준은 모든 모델에 준다. 없으면 '최근 수요'를 뺀 모델이 대여소를 구분하지 못한다.
        base = np.broadcast_to(np.nanmean(y[:, past], axis=1, keepdims=True), y.shape)
        for name, drop in MODELS.items():
            cols = [c for g, names in GROUPS.items() if g not in drop for c in names]
            x = lambda mask: np.column_stack([base[mask]] + [f[c][mask] for c in cols])  # noqa: E731, B023
            booster = lgb.train(params, lgb.Dataset(x(train), y[train]), rounds)
            out[name][test] = booster.predict(x(test))
            log(month, name, int(train.sum()), int(test.sum()), flush=True)
    return out, scored


def daily(y, out, ok, days):
    """방법 × 날짜별 오차 합. 여기서부터의 채점은 이 표만으로 다시 할 수 있다."""
    rows = []
    for d in np.flatnonzero(days >= TEST):
        m = ok[:, d]
        for name, p in out.items():
            e = p[:, d][m] - y[:, d][m]
            rows.append({"date": f"{days[d]:%Y-%m-%d}", "method": name, "n": int(m.sum()),
                         "se": float((e ** 2).sum()), "ae": float(np.abs(e).sum()), "actual": float(y[:, d][m].sum()),
                         "predicted": float(p[:, d][m].sum())})
    return pd.DataFrame(rows)


def scores(t):
    g = t.groupby("method")[["n", "se", "ae", "actual", "predicted"]].sum()
    return {m: {"rmse": float(np.sqrt(r.se / r.n)), "mae": float(r.ae / r.n), "wape": float(r.ae / r.actual),
                "bias": float(r.predicted / r.actual - 1)} for m, r in g.iterrows()}


def difference(t, new, old, draws=5000, seed=0):
    """RMSE 차이(new - old). 가까운 날끼리 닮아서 하루가 아니라 한 주씩 다시 뽑는다."""
    week = (pd.to_datetime(t["date"]) - pd.Timestamp(TEST)).dt.days // 7
    s = t.assign(week=week).pivot_table(index="week", columns="method", values=["se", "n"], aggfunc="sum")
    se, n = s["se"][[new, old]].to_numpy(), s["n"][new].to_numpy()
    value = lambda i: float(np.subtract(*np.sqrt(se[i].sum(axis=0) / n[i].sum())))  # noqa: E731
    rng = np.random.default_rng(seed)
    b = np.sort([value(rng.integers(0, len(n), len(n))) for _ in range(draws)])
    return {"diff": value(np.arange(len(n))), "ci95": [float(b[int(draws * .025)]), float(b[int(draws * .975)])]}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--data", type=Path, required=True, help="prepare.py와 weather.py의 결과 폴더")
    a = a.parse_args()
    rows = pd.concat([pd.read_parquet(p) for p in sorted(a.data.glob("*.parquet"))])
    rows = rows[rows["date"].between(START, END)]
    rows = rows.groupby(["station", "date", "hour"], as_index=False)["count"].sum()
    weather, days = pd.read_csv(a.data / "weather.csv", parse_dates=["time"]), pd.date_range(START, END)
    stations = choose(rows)
    y = grid(rows, stations, days)
    f = build(y, days, weather)
    out, ok = predict(y, f, days)
    t = daily(y, out, ok, days)

    rain = weather.groupby(weather["time"].dt.strftime("%Y-%m-%d"))["precipitation"].sum()
    holiday = {f"{d:%Y-%m-%d}" for d, h in zip(days, f["holiday"][0, :, 0]) if h}
    parts = {"all": t, "holiday": t[t["date"].isin(holiday)], "rain_5mm": t[t["date"].map(rain) >= 5]}
    total = rows.groupby(["date", "hour"])["count"].sum().unstack(fill_value=0)
    weekend = total.index.day_of_week >= 5
    result = {
        "info": {"stations_all": int(rows["station"].nunique()), "stations_used": len(stations),
                 "missing_days": [f"{d:%Y-%m-%d}" for d in days[np.isnan(y[0, :, 0])]], "rounds": ROUNDS,
                 "params": PARAMS, "lightgbm": lgb.__version__},
        "scores": {k: {"days": int(v["date"].nunique()), **scores(v)} for k, v in parts.items() if len(v)},
        "rmse_difference": {f"{x} - {z}": difference(t, x, z) for x, z in COMPARE},
        "rentals_per_day_all_stations": {
            k: {"total": float(total[m].sum(axis=1).mean()), "8h": float(total.loc[m, 8].mean())}
            for k, m in (("weekday", ~weekend), ("weekend", weekend))}}
    res = HERE / "results"
    res.mkdir(exist_ok=True)
    t.to_csv(res / "daily.csv", index=False)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    (res / "result.json").write_text(text + "\n", "utf-8")
    print(text)


if __name__ == "__main__":
    main()
