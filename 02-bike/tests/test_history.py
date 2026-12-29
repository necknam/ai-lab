import json
import sys
import zipfile
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import prepare_history as h  # noqa: E402

HEAD = '"자전거번호","대여일시","대여 대여소번호"\n'


@pytest.fixture
def files(tmp_path, monkeypatch):
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        for m in ("01", "02", "03"):
            rows = "".join(f'"A","2025-{m}-01 0{t}:59:59","00102"\n' for t in (7, 7, 7, 8)) + '"A",\\N,"00102"\n'
            z.writestr(f"이력_25{m}.csv", (HEAD + rows).encode("cp949"))
    monkeypatch.setattr(h, "__file__", str(tmp_path / "x.py"))  # 실제 results를 덮어쓰지 않게 한다.
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "a.zip"), "--data", str(tmp_path)])
    return tmp_path


def hourly(folder, counts):
    for m in h.CHECK:
        pd.DataFrame({"station": 102, "date": pd.Timestamp(f"{m[:4]}-{m[4:]}-01"), "hour": [7, 8],
                      "count": counts}).to_parquet(folder / f"{m}.parquet")


def test_writes_february_when_both_months_match(files):
    hourly(files, [3, 1])
    h.main()
    assert pd.read_parquet(files / "202502.parquet")["count"].tolist() == [3, 1]
    r = json.loads((files / "results/history_check.json").read_text("utf-8"))
    assert r["passed"] and r["202501"]["unread_rows"] == 1


def test_does_not_write_february_when_the_total_differs(files):
    hourly(files, [30, 10])  # 상관은 1이지만 건수가 다르다.
    h.main()
    assert not (files / "202502.parquet").exists()
