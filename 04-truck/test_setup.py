"""검사, 방법, 읽기, 실행 흐름을 만든 좌표로 시험한다."""
import itertools
import json
import random
import sys

import pandas as pd
import pytest

import prepare
import run


def made_stations(n=300, seed=1):
    rng = random.Random(seed)
    return [(rng.uniform(37.50, 37.58), rng.uniform(126.92, 127.04)) for _ in range(n)]


def distances(points):
    return [[run.meters(a, b) for b in points] for a in points]


def test_meters():
    assert run.meters((37.5, 127.0), (37.5, 127.0)) == 0
    assert run.meters((37.0, 127.0), (38.0, 127.0)) == pytest.approx(111_195 * 1.3, abs=2)


def test_problem_is_fixed_and_balanced():
    points, demand = run.problem(made_stations(), 30, 0)
    assert (points, demand) == run.problem(made_stations(), 30, 0)
    assert len(points) == len(demand) == 31 and demand[0] == 0 and sum(demand) == 0
    assert all(1 <= abs(d) <= run.MOST for d in demand[1:])
    assert run.MOST * 2 <= run.CAPACITY  # 막다른 길이 없다는 근거


def test_check_catches_wrong_answers():
    points = [(37.5, 127.0 + i / 100) for i in range(5)]
    demand = [0, 10, 10, -10, -10]
    path = [0, 1, 3, 2, 4, 0]
    assert run.check(path[1:-1], points, demand) == sum(run.meters(points[a], points[b]) for a, b in zip(path, path[1:]))
    for wrong in ([1, 3, 2], [1, 3, 2, 4, 4], [1, 3, 2, 2], [0, 1, 3, 2, 4], [3, 1, 2, 4]):
        with pytest.raises(ValueError):
            run.check(wrong, points, demand)
    with pytest.raises(ValueError):  # 정원 초과
        run.check([1, 2, 3, 4], points, [0, 10, 11, -11, -10])
    with pytest.raises(ValueError):  # 빈 트럭이 아님
        run.check([1, 2, 3, 4], points, [0, 5, 5, -4, -4])


def brute(points, demand):
    lengths = []
    for route in itertools.permutations(range(1, len(points))):
        try:
            lengths.append(run.check(list(route), points, demand))
        except ValueError:
            pass
    return min(lengths)


def test_exact_matches_brute_force():
    for i in range(10):
        points, demand = run.problem(made_stations(), 6, i)
        route = run.exact(distances(points), demand)
        assert run.check(route, points, demand) == brute(points, demand)


def test_methods_pass_check_and_do_not_beat_exact(monkeypatch):
    monkeypatch.setattr(run, "SECONDS", {"ortools_1s": 0.2, "ortools_10s": 0.4})
    for i in range(3):
        points, demand = run.problem(made_stations(), 8, i)
        dist = distances(points)
        lengths = {m: run.check(run.solve(m, dist, demand), points, demand) for m in run.METHODS}
        assert min(lengths.values()) == lengths["exact"]
        assert lengths["nearest_2opt"] <= lengths["nearest"]


def test_nearest_never_gets_stuck():
    for i in range(200):
        points, demand = run.problem(made_stations(), 12, i)
        run.check(run.nearest(distances(points), demand), points, demand)


def test_prepare_finds_columns_by_range(tmp_path):
    rows = [["대여소 현황", None, None, None], ["번호", "이름", "x", "y"],
            ["101", "가", "37.55", "126.91"], ["102", "나", "0", "0"], ["103", "다", "37.56", "126.92"]]
    for path in (tmp_path / "a.csv", tmp_path / "a.xlsx"):
        table = pd.DataFrame(rows)
        if path.suffix == ".csv":
            table.to_csv(path, header=False, index=False, encoding="cp949")
        else:
            table.to_excel(path, header=False, index=False)
        out = prepare.reduce(prepare.open_table(path))
        assert list(out.columns) == ["번호", "위도", "경도"]
        assert out.values.tolist() == [["101", 37.55, 126.91], ["103", 37.56, 126.92]]


def test_run_finishes_and_resumes(tmp_path, monkeypatch):
    stations = tmp_path / "stations.csv"
    pd.DataFrame([(i, *p) for i, p in enumerate(made_stations())], columns=["번호", "위도", "경도"]).to_csv(
        stations, index=False)
    monkeypatch.setattr(run, "OUT", tmp_path / "results")
    monkeypatch.setattr(run, "SIZES", (6, 8))
    monkeypatch.setattr(run, "EXACT_SIZE", 6)
    monkeypatch.setattr(run, "PROBLEMS", 2)
    monkeypatch.setattr(run, "SECONDS", {"ortools_1s": 0.1, "ortools_10s": 0.2})

    def main(*argv):
        monkeypatch.setattr(sys, "argv", ["run.py", "--stations", str(stations), *argv])
        run.main()

    log = tmp_path / "results" / "runs.jsonl"
    main("--limit", "1")
    first = log.read_text("utf-8")
    assert len(run.read(log)) == 5
    main()
    assert log.read_text("utf-8").startswith(first)
    rows = run.read(log)
    assert len(rows) == len({(r["n"], r["problem"], r["method"]) for r in rows}) == 2 * 5 + 2 * 4
    main()
    main("--summary")
    assert len(run.read(log)) == len(rows)
    result = json.loads((tmp_path / "results" / "result.json").read_text("utf-8"))
    assert result["6"]["problems"] == 2 and result["6"]["methods"]["exact"]["optimal"] == 2
    assert result["8"]["methods"]["nearest"]["reduction_pct"] == 0 and "exact" not in result["8"]["methods"]
    stations.write_text(stations.read_text("utf-8") + "999,37.5,127.0\n", "utf-8")
    with pytest.raises(SystemExit):
        main()


def test_failure_counts_as_nearest():
    rows = [{"n": 30, "problem": 0, "method": m, "meters": None if m == "ortools_1s" else 1000, "seconds": 0.0}
            for m in run.METHODS if m != "exact"]
    got = run.summarize(rows)["30"]["methods"]["ortools_1s"]
    assert got["failed"] == 1 and got["reduction_pct"] == 0 and got["km"] == 1.0
