"""작은 가짜 자료로 확인한다: 미래를 보지 않는지, 판단과 검사가 맞는지, 매일 작업이 되감기와 같은지."""
import numpy as np
import pandas as pd
import pytest

import daily
import pipeline as p
import simulate
from features import usable


def fake(change=None, stations=12):
    """change 날짜부터 이용이 두 배가 되는 자료."""
    rng = np.random.default_rng(0)
    days = pd.date_range("2025-05-01", "2026-02-10")
    mean = np.full((stations, len(days), 24), 3.0)
    if change:
        mean[:, days >= change] *= 2
    c = rng.poisson(mean)
    s, d, h = np.nonzero(c)
    rows = pd.DataFrame({"station": (s + 1).astype("int32"), "date": days[d], "hour": h.astype("int8"),
                         "count": c[s, d, h].astype("int32")})
    time = pd.date_range(p.START, "2026-02-28 23:00", freq="h")
    names = ["temperature_2m", "precipitation", "relative_humidity_2m", "wind_speed_10m"]
    return rows, pd.DataFrame({"time": time, **{f"{n}_previous_day1": rng.random(len(time)) for n in names}})


@pytest.fixture(autouse=True)
def quick(monkeypatch, tmp_path):
    monkeypatch.setattr(p, "ROUNDS", 20)
    monkeypatch.setenv("OPS_HOME", str(tmp_path / "ops"))
    monkeypatch.setattr(simulate, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(simulate, "print", lambda *a, **k: None, raising=False)


def test_future_is_not_used():
    """뒤의 자료를 바꿔도 그 전날 밤의 학습과 예측은 같아야 한다."""
    rows, weather = fake()
    changed = rows.copy()
    changed.loc[changed["date"] >= "2026-01-10", "count"] *= 9
    out = []
    for r in (rows, changed):
        y, f, days, _ = p.table(r, weather, "2026-01-31")
        d = days.get_loc(pd.Timestamp("2026-01-10"))
        out.append(p.predict(p.train(y, f, d), f, d))
    assert np.array_equal(*out)


def test_should_retrain():
    good, bad = {"predicted": 95, "actual": 100}, {"predicted": 85, "actual": 100}
    assert not p.should_retrain([good] * 7, 30)
    assert p.should_retrain([good] * 7 + [bad] * 7, 7)
    assert not p.should_retrain([bad] * 7, 6)   # 학습한 지 얼마 안 됨
    assert not p.should_retrain([bad] * 6, 30)  # 기록이 모자람


def test_check():
    rows, _ = fake()
    day = rows[rows["date"] == "2026-01-10"]
    recent = [p.profile(day)] * 28
    assert p.check(day, recent) == []
    assert p.check(day.iloc[:0], recent) and p.check(pd.concat([day, day]), recent)
    assert p.check(day[day["hour"] < 12], recent) and p.check(day.assign(count=day["count"] * 4), recent)
    assert p.check(day[day["station"] <= 5], recent)


def test_daily_matches_replay():
    """같은 자료라면 파일로 이어 붙인 매일 작업과 되감기의 학습 날짜, 채점이 같아야 한다."""
    rows, weather = fake(change="2026-01-05")
    y, f, days, _ = p.table(rows, weather, "2026-01-31")
    log = simulate.replay("drift", y, usable(y, f), days, simulate.Models(y, f))
    daily.setup(rows, weather, "2026-01-01")
    for d in pd.date_range("2026-01-01", "2026-01-20"):
        rows[rows["date"] == d].to_parquet(daily.home() / "inbox" / f"{daily.iso(d)}.parquet", index=False)
        assert daily.check(d)
        s, want = daily.score(d), next(r for r in log if r["date"] == daily.iso(d))
        assert s["n"] == want["n"] and s["se"] == pytest.approx(want["se"], rel=1e-4)
        again = daily.need_retrain(d)
        tomorrow = next(r for r in log if r["date"] == daily.iso(d + pd.Timedelta(days=1)))
        assert again == tomorrow["retrained"]
        if again:
            daily.retrain(d)
        daily.forecast(d)
    assert sum(r["retrained"] for r in log) >= 1


def test_bad_day_is_kept_out_and_served():
    from fastapi.testclient import TestClient

    import serve
    rows, weather = fake()
    daily.setup(rows, weather, "2026-01-01")
    day = rows[rows["date"] == "2026-01-01"]
    pd.concat([day, day]).to_parquet(daily.home() / "inbox" / "2026-01-01.parquet")
    assert not daily.check("2026-01-01") and not daily.check("2026-01-01")
    assert not list((daily.home() / "accepted").iterdir())
    assert len((daily.home() / "alerts.jsonl").read_text("utf-8").splitlines()) == 1
    daily.forecast("2026-01-01")
    web = TestClient(serve.app)
    got = web.get("/forecast/1", params={"date": "2026-01-02"})
    assert got.status_code == 200 and len(got.json()["rentals_by_hour"]) == 24
    assert web.get("/forecast/999", params={"date": "2026-01-02"}).status_code == 404
    assert web.get("/forecast/1", params={"date": "2026-03-01"}).status_code == 404
    assert web.get("/health").json() == {"latest_forecast": "2026-01-02"}


def test_missing_day_is_filled_for_features_only():
    """버린 날은 지난주 같은 요일로 채워 특징을 만든다. 정답은 빈 채로 두어 학습과 채점에 쓰지 않는다."""
    rows, weather = fake()
    y, f, days, _ = p.table(rows[rows["date"] != "2026-01-09"], weather, "2026-01-31")
    d = days.get_loc(pd.Timestamp("2026-01-09"))
    assert np.isnan(y[:, d]).all() and not usable(y, f)[:, d].any()
    assert np.array_equal(f["lag1"][:, d + 1], y[:, d - 7])
