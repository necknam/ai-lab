"""전날 밤 12시에 다음 날 24시간을 예측한다고 보고, 그때 알 수 있는 것만 특징으로 만든다."""
import holidays
import numpy as np
import pandas as pd

GROUPS = {
    "recent": ["lag1", "lag7", "lag14", "lag21", "lag28", "week4", "mean7", "mean28", "total1", "total7"],
    "last_year": ["lag364", "year3"],
    "calendar": ["hour", "weekday"],
    "holiday": ["holiday", "holiday_before", "holiday_after", "holiday_lag7", "holidays_in_week4"],
    "weather": ["temp", "rain", "humidity", "wind", "rain_day", "rain_day_before",
                "rain_day_lag7"],
}


def grid(rows, stations, days):
    """(대여소, 날짜, 24시간) 배열. 기록이 없는 시간은 0, 도시 전체 기록이 없는 날은 빈 값."""
    rows = rows[rows["station"].isin(stations) & rows["date"].isin(days)]
    y = np.zeros((len(stations), len(days), 24), "float32")
    s, d = pd.Index(stations).get_indexer(rows["station"]), days.get_indexer(rows["date"])
    np.add.at(y, (s, d, rows["hour"].to_numpy()), rows["count"].to_numpy())
    y[:, y.sum(axis=(0, 2)) == 0] = np.nan
    return y


def lag(y, k):
    out = np.full_like(y, np.nan)
    out[:, k:] = y[:, :-k]
    return out


def mean(parts):
    """빈 값을 뺀 평균. 모두 비었으면 빈 값."""
    n = sum(~np.isnan(p) for p in parts).astype("float32")
    total = sum(np.nan_to_num(p) for p in parts)
    return np.where(n > 0, total / np.maximum(n, 1), np.nan).astype("float32")


def build(y, days, weather):
    """특징 이름 → (대여소, 날짜, 24) 배열. days는 빠짐없이 이어진 날짜."""
    shape = y.shape
    by_day = lambda v: np.broadcast_to(np.asarray(v, "float32")[None, :, None], shape)  # noqa: E731
    f = {f"lag{k}": lag(y, k) for k in (1, 7, 14, 21, 28)}
    f["week4"] = mean([f["lag7"], f["lag14"], f["lag21"], f["lag28"]])
    f["mean7"], f["mean28"] = (mean([lag(y, k) for k in range(1, n + 1)]) for n in (7, 28))
    f["lag364"] = lag(y, 364)  # 작년 같은 주, 같은 요일
    f["year3"] = mean([lag(y, k) for k in (357, 364, 371)])
    f["total1"] = np.broadcast_to(f["lag1"].sum(axis=2, keepdims=True), shape)
    f["total7"] = np.broadcast_to(f["mean7"].sum(axis=2, keepdims=True), shape)
    f["hour"] = np.broadcast_to(np.arange(24, dtype="float32"), shape)
    f["weekday"] = by_day(days.day_of_week)
    kr = holidays.KR(years=range(days[0].year - 1, days[-1].year + 2))
    off = lambda shift: np.array([(d + pd.Timedelta(days=shift)) in kr for d in days], "float32")  # noqa: E731
    f["holiday"], f["holiday_before"], f["holiday_after"] = by_day(off(0)), by_day(off(-1)), by_day(off(1))
    f["holiday_lag7"] = by_day(off(-7))
    f["holidays_in_week4"] = by_day(off(-7) + off(-14) + off(-21) + off(-28))
    w = weather.set_index("time").reindex(pd.date_range(days[0], periods=len(days) * 24, freq="h"))
    for name, col in (("temp", "temperature_2m"), ("rain", "precipitation"), ("humidity", "relative_humidity_2m"),
                      ("wind", "wind_speed_10m")):
        v = w[f"{col}_previous_day1"].to_numpy("float32").reshape(len(days), 24)
        f[name] = np.broadcast_to(v[None], shape)
        if name == "rain":
            day = v.sum(axis=1)
            before = lambda k: np.concatenate([np.full(k, np.nan, "float32"), day[:-k]])  # noqa: E731, B023
            f["rain_day"], f["rain_day_before"], f["rain_day_lag7"] = by_day(day), by_day(before(1)), by_day(before(7))
    return f


def usable(y, f):
    """채점할 칸: 실제 값과 최근 기준선이 있고, 최근 7일에 한 번이라도 빌려 간 대여소."""
    return ~np.isnan(y) & ~np.isnan(f["lag7"]) & ~np.isnan(f["week4"]) & (f["total7"] > 0)
