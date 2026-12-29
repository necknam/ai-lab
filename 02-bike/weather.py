"""하루 전에 나온 서울 날씨 예보(Open-Meteo). 실제 날씨를 넣으면 미래를 아는 셈이라 쓰지 않는다."""
import argparse
import json
import urllib.request
from pathlib import Path

import pandas as pd

URL = ("https://previous-runs-api.open-meteo.com/v1/forecast?latitude=37.5665&longitude=126.978"
       "&timezone=Asia%2FSeoul&start_date={start}&end_date={end}&hourly={fields}")
FIELDS = ["temperature_2m", "precipitation", "relative_humidity_2m", "wind_speed_10m"]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--start", default="2024-07-01")
    a.add_argument("--end", default="2026-06-30")
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args()
    # precipitation은 비 온 날을 나누어 채점할 때만 쓴다. 모델에는 넣지 않는다.
    fields = [f"{f}_previous_day1" for f in FIELDS] + ["precipitation"]
    with urllib.request.urlopen(URL.format(start=a.start, end=a.end, fields=",".join(fields)), timeout=120) as r:
        d = pd.DataFrame(json.load(r)["hourly"])
    d["time"] = pd.to_datetime(d["time"])
    print(d.isna().mean().round(3).to_dict(), len(d), "시간")
    d.to_csv(a.out / "weather.csv", index=False)


if __name__ == "__main__":
    main()
