"""매일 밤 하는 일: 자료 검사, 어제 예측 채점, 다시 학습할지 판단, 학습, 내일 예측.

simulate.py(규칙 비교)와 dags/bike_daily.py(Airflow)가 같은 함수를 쓴다.
"""
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "02-bike"))
from features import GROUPS, build, grid, usable  # noqa: E402

START, TEST, END = "2024-07-01", "2026-01-01", "2026-06-30"
COLUMNS = [c for names in GROUPS.values() for c in names]
ROUNDS = 400
PARAMS = {"objective": "poisson", "learning_rate": 0.05, "num_leaves": 127, "min_data_in_leaf": 200,
          "feature_fraction": 0.8, "seed": 20261229, "deterministic": True, "force_row_wise": True, "verbose": -1}
WINDOW, LIMIT, COOLDOWN = 7, 0.10, 7  # 최근 7일 합계가 실제와 10% 넘게 다르면 다시 학습. 한 번 학습하면 7일 쉰다
TOTAL_RANGE, MIN_STATIONS = (1 / 3, 3), 0.5  # 평소(최근 28일의 가운데 값)와 비교


# 자료 검사 -------------------------------------------------------------------

def profile(rows):
    return {"total": float(rows["count"].sum()), "stations": int(rows["station"].nunique())}


def check(rows, recent):
    """하루치 자료에서 이상한 점을 글로 돌려준다. recent는 최근 28일의 profile 목록."""
    if rows.empty:
        return ["자료가 없음"]
    out = []
    if rows.duplicated(["station", "hour"]).any():
        out.append("같은 대여소와 시각이 두 번 있음")
    if (rows["count"] < 0).any():
        out.append("음수가 있음")
    missing = sorted(set(range(24)) - set(rows["hour"]))
    if missing:
        out.append(f"기록이 하나도 없는 시각 {len(missing)}개")
    if recent:
        now = profile(rows)
        total = now["total"] / np.median([r["total"] for r in recent])
        stations = now["stations"] / np.median([r["stations"] for r in recent])
        if not TOTAL_RANGE[0] <= total <= TOTAL_RANGE[1]:
            out.append(f"대여 건수가 평소의 {total:.2f}배")
        if stations < MIN_STATIONS:
            out.append(f"기록이 있는 대여소가 평소의 {stations:.0%}")
    return out


# 학습과 예측 -----------------------------------------------------------------

def fill(y):
    """자료가 없는 날을 지난주 같은 요일로 채운다. 특징을 만들 때만 쓰고 학습의 정답과 채점에는 쓰지 않는다.

    모델은 어제 자료가 빈 상황을 배운 적이 없어서, 비워 두면 다음 날 예측이 크게 빗나간다.
    """
    y = y.copy()
    for d in range(7, y.shape[1]):
        if np.isnan(y[:, d]).all():
            y[:, d] = y[:, d - 7]
    return y


def table(rows, weather, last):
    """START부터 last까지의 실제 값 y와 특징 f. 아직 오지 않은 날의 y는 빈 값이다."""
    days = pd.date_range(START, last)
    stations = np.sort(rows["station"].unique())
    y = grid(rows, stations, days)
    return y, build(fill(y), days, weather), days, stations


def matrix(f, base, mask):
    level = np.broadcast_to(base[:, None, :], mask.shape)
    return np.column_stack([level[mask]] + [f[c][mask] for c in COLUMNS])


def train(y, f, until):
    """until째 날 앞까지로 학습한다. 대여소의 평소 수준(base)은 모델과 함께 보관한다."""
    start = time.time()
    base = np.nanmean(y[:, :until], axis=1)
    mask = usable(y, f)
    mask[:, until:] = False
    booster = lgb.train(PARAMS, lgb.Dataset(matrix(f, base, mask), y[mask]), ROUNDS)
    return {"booster": booster, "base": base, "rows": int(mask.sum()), "seconds": round(time.time() - start, 1)}


def predict(model, f, d):
    """d째 날의 (대여소, 24시간) 예측."""
    day = {c: f[c][:, d:d + 1] for c in COLUMNS}
    mask = np.ones(day[COLUMNS[0]].shape, bool)
    return model["booster"].predict(matrix(day, model["base"], mask)).reshape(-1, 24)


# 채점과 판단 -----------------------------------------------------------------

def score(actual, predicted, ok):
    e = (predicted - actual)[ok]
    return {"n": int(ok.sum()), "se": float((e ** 2).sum()), "actual": float(actual[ok].sum()),
            "predicted": float(predicted[ok].sum())}


def bias(scores):
    """예측 합계가 실제보다 얼마나 많은지. +0.1이면 10% 많게 예측한 것이다."""
    return sum(s["predicted"] for s in scores) / sum(s["actual"] for s in scores) - 1


def should_retrain(scores, days_since_training):
    """최근 WINDOW일의 예측 합계가 실제와 LIMIT 넘게 다르고, 학습한 지 COOLDOWN일이 지났으면 참."""
    recent = scores[-WINDOW:]
    return len(recent) == WINDOW and days_since_training >= COOLDOWN and abs(bias(recent)) > LIMIT
