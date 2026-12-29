"""시간대별 2025년 2월 파일에 다른 자료(거치대 수량)가 올라와 있어, 대여이력에서 2월을 직접 센다.

1월과 3월에서 시간대별 자료와 맞춰 보고, 미리 정한 기준을 모두 통과할 때만 2월을 저장한다.
"""
import argparse
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

CHECK, TARGET = ("202501", "202503"), "202502"
MAX_TOTAL_DIFF, MIN_CORR = 0.01, 0.99  # run.py 결과를 보기 전에 정한 기준
KEY = ["station", "date", "hour"]


def count(archive, month):
    """대여 시각과 대여 대여소 기준으로 센다. 대여소 번호나 시각을 읽을 수 없는 줄은 빼고 그 수를 돌려준다."""
    # zip 안의 한글 이름은 깨질 수 있어 끝의 연월로 찾는다.
    name, = [n for n in archive.namelist() if n.endswith(f"_{month[2:]}.csv")]
    parts, unread = [], 0
    with archive.open(name) as f:
        for c in pd.read_csv(f, encoding="cp949", usecols=["대여일시", "대여 대여소번호"], dtype=str,
                             chunksize=1_000_000):
            time = pd.to_datetime(c["대여일시"], errors="coerce")
            station = pd.to_numeric(c["대여 대여소번호"].str.extract(r"(\d+)")[0])
            ok = time.notna() & station.notna()
            unread += int((~ok).sum())
            parts.append(pd.DataFrame({"station": station[ok].astype("int32"), "date": time[ok].dt.normalize(),
                                       "hour": time[ok].dt.hour.astype("int8"), "count": 1}).groupby(KEY).sum())
    out = pd.concat(parts).groupby(KEY).sum().reset_index()
    return out.astype({"count": "int32"}), unread


def compare(history, hourly):
    """한쪽에만 있는 칸은 0으로 본다. 둘 다 없는 칸은 넣지 않아 상관이 부풀지 않는다."""
    both = pd.concat([history.set_index(KEY)["count"], hourly.set_index(KEY)["count"]], axis=1).fillna(0).to_numpy()
    a, b = both.sum(axis=0)
    return {"history": int(a), "hourly": int(b), "total_diff": float(a / b - 1),
            "corr": float(np.corrcoef(both.T)[0, 1]), "same_cells": float((both[:, 0] == both[:, 1]).mean())}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("zip", type=Path)
    a.add_argument("--data", type=Path, required=True, help="prepare.py의 결과 폴더")
    a = a.parse_args()
    report = {"max_total_diff": MAX_TOTAL_DIFF, "min_corr": MIN_CORR}
    with zipfile.ZipFile(a.zip) as archive:
        for month in CHECK:
            d, unread = count(archive, month)
            report[month] = compare(d, pd.read_parquet(a.data / f"{month}.parquet")) | {"unread_rows": unread}
        report["passed"] = all(abs(report[m]["total_diff"]) <= MAX_TOTAL_DIFF and report[m]["corr"] >= MIN_CORR
                               for m in CHECK)
        if report["passed"]:
            d, unread = count(archive, TARGET)
            report[TARGET] = {"rentals": int(d["count"].sum()), "days": int(d["date"].nunique()),
                              "first": f"{d['date'].min():%Y-%m-%d}", "last": f"{d['date'].max():%Y-%m-%d}",
                              "stations": int(d["station"].nunique()), "unread_rows": unread,
                              "min_hours_in_a_day": int(d.groupby("date")["hour"].nunique().min())}
            d.to_parquet(a.data / f"{TARGET}.parquet", index=False)
    text = json.dumps(report, ensure_ascii=False, indent=1)
    results = Path(__file__).parent / "results"
    results.mkdir(exist_ok=True)
    (results / "history_check.json").write_text(text + "\n", "utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
