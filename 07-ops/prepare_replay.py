"""replay_airflow.sh가 쓸 폴더를 만든다.  OPS_HOME=<폴더> python prepare_replay.py 2026-01-01 2026-01-31 --break 2026-01-20

--break 날짜에는 대여 건수 대신 거치대 수를 넣어, 이상한 자료가 막히는지 본다.
"""
import argparse

import numpy as np
import pandas as pd

import daily
from simulate import read


def main():
    a = argparse.ArgumentParser()
    a.add_argument("first")
    a.add_argument("last")
    a.add_argument("--break", dest="broken")
    a = a.parse_args()
    rows, weather = read()
    daily.setup(rows, weather, a.first)
    rng = np.random.default_rng(0)
    for d in pd.date_range(a.first, a.last):
        day = rows[rows["date"] == d]
        if daily.iso(d) == a.broken:
            racks = {s: int(rng.integers(5, 31)) for s in day["station"].unique()}
            day = pd.DataFrame([(s, d, h, n) for s, n in racks.items() for h in range(24)], columns=day.columns)
        day.to_parquet(daily.home() / "inbox" / f"{daily.iso(d)}.parquet", index=False)


if __name__ == "__main__":
    main()
