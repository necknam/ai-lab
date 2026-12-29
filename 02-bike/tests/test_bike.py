import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import run  # noqa: E402
from features import GROUPS, build, grid, usable  # noqa: E402
from prepare import reduce  # noqa: E402

DAYS = pd.date_range("2024-12-01", "2026-02-10")


def weather(days):
    t = pd.date_range(days[0], periods=len(days) * 24, freq="h")
    cols = ("temperature_2m", "precipitation", "relative_humidity_2m", "wind_speed_10m")
    return pd.DataFrame({"time": t, **{f"{c}_previous_day1": np.arange(len(t)) % 7. for c in cols}})


def demand(days, stations=6, seed=0):
    rate = np.ones((stations, len(days), 24)) * np.linspace(1, 6, stations)[:, None, None]
    rate[:, days.day_of_week >= 5] *= .3
    return np.random.default_rng(seed).poisson(rate).astype("float32")


@pytest.mark.parametrize("encoding", ["cp949", "utf-8-sig"])
def test_reduce_sums_over_age_and_sex(tmp_path, encoding):
    p = tmp_path / "a.csv"
    p.write_text('"대여일자","대여시간","대여소번호","대여소명","성별","이용건수","이용시간"\n'
                 '"2026-01-01","08","00102","가","F",2,10\n"2026-01-01","08","00102","가","M",3,20\n', encoding)
    r = reduce(p)
    assert r.to_dict("records") == [{"station": 102, "date": pd.Timestamp("2026-01-01"), "hour": 8, "count": 5}]


def test_reduce_stops_on_unknown_columns(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("날짜,시각\n1,2\n", "utf-8")
    with pytest.raises(ValueError, match="열을 하나로"):
        reduce(p)


def test_grid_marks_days_without_any_record():
    rows = pd.DataFrame({"station": [1, 1], "date": [DAYS[0], DAYS[2]], "hour": [8, 9], "count": [4, 5]})
    y = grid(rows, np.array([1, 2]), DAYS[:3])
    assert y[0, 0, 8] == 4 and y[1, 0].sum() == 0 and np.isnan(y[:, 1]).all()


def test_features_never_see_the_day_they_predict_or_later():
    y, day = demand(DAYS), 400
    changed = y.copy()
    changed[:, day:] = 999
    a, b = build(y, DAYS, weather(DAYS)), build(changed, DAYS, weather(DAYS))
    assert set(a) == {c for names in GROUPS.values() for c in names}
    for name in a:
        np.testing.assert_array_equal(a[name][:, :day + 1], b[name][:, :day + 1], err_msg=name)


def test_baselines_and_holidays():
    y = demand(DAYS)
    f = build(y, DAYS, weather(DAYS))
    d = DAYS.get_loc("2026-01-01")
    assert f["lag7"][0, d, 8] == y[0, d - 7, 8]
    assert f["week4"][0, d, 8] == pytest.approx(np.mean([y[0, d - k, 8] for k in (7, 14, 21, 28)]))
    assert f["holiday"][0, d, 0] == 1 and f["holiday_lag7"][0, d, 0] == 1  # 1월 1일의 7일 전은 성탄절
    assert f["lag364"][0, d, 8] == y[0, d - 364, 8] and DAYS[d].day_name() == DAYS[d - 364].day_name()
    assert not usable(y, f)[:, :7].any()


def test_end_to_end():
    y = demand(DAYS)
    f = build(y, DAYS, weather(DAYS))
    params = run.PARAMS | {"min_data_in_leaf": 20, "num_leaves": 7}
    out, ok = run.predict(y, f, DAYS, params, 60, log=lambda *a, **k: None)
    t = run.daily(y, out, ok, DAYS)
    assert t["date"].min() == "2026-01-01" and set(t["method"]) == set(run.MODELS) | set(run.BASELINES)
    s = run.scores(t)
    assert s["model"]["rmse"] < s["last_week"]["rmse"]
    d = run.difference(t, "model", "last_week", draws=200)
    assert d["diff"] == pytest.approx(s["model"]["rmse"] - s["last_week"]["rmse"])
    assert d["ci95"][0] <= d["diff"] <= d["ci95"][1] < 0
