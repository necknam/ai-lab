"""월별 CSV를 (대여소, 날짜, 시각)별 대여 건수로 줄인다. 줄인 뒤에는 원본을 지워도 된다."""
import argparse
from pathlib import Path

import pandas as pd

# 달마다 열 이름이 조금씩 다를 수 있어 후보 중 정확히 하나를 찾는다.
COLUMNS = {"date": ("대여일자", "대여일시"), "hour": ("대여시간",),
           "station": ("대여소번호", "대여소ID"), "count": ("이용건수",)}


def open_csv(path):
    for encoding in ("utf-8-sig", "cp949"):
        try:
            head = pd.read_csv(path, encoding=encoding, nrows=5)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"{path}: 인코딩을 알 수 없습니다.")
    names = {c.strip().strip("'\"").replace(" ", ""): c for c in head.columns}
    use = {}
    for key, options in COLUMNS.items():
        hit = [names[o] for o in options if o in names]
        if len(hit) != 1:
            raise ValueError(f"{path}: {key} 열을 하나로 정할 수 없습니다. 열: {list(head.columns)}")
        use[hit[0]] = key
    return pd.read_csv(path, encoding=encoding, usecols=list(use), dtype=str, chunksize=1_000_000), use


def reduce(path):
    chunks, use = open_csv(path)
    parts = []
    for c in chunks:
        c = c.rename(columns=use)
        c = pd.DataFrame({"station": c["station"].str.extract(r"(\d+)")[0].astype("int32"),
                          "date": pd.to_datetime(c["date"].str.strip("' ").str[:10]),
                          "hour": c["hour"].str.extract(r"(\d+)")[0].astype("int8"),
                          "count": c["count"].astype("float").astype("int32")})
        parts.append(c.groupby(["station", "date", "hour"], as_index=False)["count"].sum())
    out = pd.concat(parts).groupby(["station", "date", "hour"], as_index=False)["count"].sum()
    if not out["hour"].between(0, 23).all():
        raise ValueError(f"{path}: 시각이 0~23을 벗어납니다.")
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("csv", type=Path, nargs="+")
    a.add_argument("--out", type=Path, required=True, help="줄인 파일을 둘 폴더")
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for path in a.csv:
        d = reduce(path)
        months = d["date"].dt.strftime("%Y%m")
        month = months.mode()[0]
        d.to_parquet(a.out / f"{month}.parquet", index=False)
        print(f"{path.name} → {month}: {d['date'].min():%Y-%m-%d}~{d['date'].max():%Y-%m-%d}, "
              f"{d['date'].nunique()}일, 다른 달 {int((months != month).sum())}줄, 대여소 {d['station'].nunique()}곳, "
              f"대여 {d['count'].sum():,}건", flush=True)


if __name__ == "__main__":
    main()
