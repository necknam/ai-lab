"""서울시 공공자전거 대여소 정보(xlsx나 csv)를 번호,위도,경도 CSV로 줄인다.

  python prepare.py <받은 파일> --out stations.csv
"""
import argparse
from pathlib import Path

import pandas as pd

LAT, LON = (37.4, 37.7), (126.7, 127.2)


def open_table(path):
    """제목 줄이 몇 줄인지 몰라, 모든 줄을 글자로 읽는다."""
    if path.suffix.lower() == ".xlsx":
        return pd.read_excel(path, header=None, dtype=str)
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(path, header=None, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: 인코딩을 알 수 없습니다.")


def reduce(table):
    """위도, 경도는 서울 범위의 값이 가장 많은 열로 정한다. 번호는 첫 열이다."""
    numbers = table.apply(pd.to_numeric, errors="coerce")
    found = {}
    for name, (low, high) in (("위도", LAT), ("경도", LON)):
        inside = numbers.apply(lambda c: c.between(low, high))
        if not inside.to_numpy().any():
            raise ValueError(f"{name}로 볼 수 있는 열이 없습니다.")
        column = inside.sum().idxmax()
        found[name] = numbers[column].where(inside[column])
    out = pd.DataFrame({"번호": table.iloc[:, 0], **found}).dropna()
    return out.drop_duplicates("번호")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("file", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    table = open_table(args.file)
    out = reduce(table)
    out.to_csv(args.out, index=False, encoding="utf-8")
    print(f"{len(table)}줄에서 대여소 {len(out)}곳을 저장했습니다.")
    print(out.head().to_string(index=False))


if __name__ == "__main__":
    main()
