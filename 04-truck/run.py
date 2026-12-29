"""따릉이를 옮기는 트럭 한 대의 경로를 방법별로 만들고 총 이동 거리를 비교한다.

  python run.py --limit 3     # 문제 3개(크기마다 1개)만
  python run.py               # 전체. 멈춰도 이어서 실행된다
  python run.py --summary     # 결과만 다시 계산
"""
import argparse
import csv
import hashlib
import json
import math
import random
import time
from pathlib import Path

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

HERE = Path(__file__).parent
OUT = HERE / "results"
SIZES, PROBLEMS, SEED = (10, 30, 100), 30, 20261229
CAPACITY, MOST = 20, 10  # 트럭 정원, 대여소 한 곳에서 싣거나 내리는 최대 대수
ROAD = 1.3  # 직선거리에 곱하는 도로 보정. 가정이다.
SECONDS = {"ortools_1s": 1, "ortools_10s": 10}
EXACT_SIZE = 10
METHODS = ("nearest", "nearest_2opt", *SECONDS, "exact")


def meters(a, b):
    """(위도, 경도) 두 점의 직선거리 x 도로 보정. 정수 미터."""
    (lat1, lon1), (lat2, lon2) = ((math.radians(x), math.radians(y)) for x, y in (a, b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return round(2 * 6_371_000 * math.asin(math.sqrt(h)) * ROAD)


def problem(stations, n, i):
    """한 곳을 무작위로 고르고 거기서 가까운 n곳을 문제로 삼는다. 0번은 차고지(n곳의 가운데).

    (좌표, 대수)를 돌려준다. 대수는 +면 싣고 -면 내리며 합은 0이다. 실제 수요가 아니다.
    """
    rng = random.Random(f"{SEED}/{n}/{i}")
    center = rng.choice(stations)
    points = sorted(stations, key=lambda p: meters(center, p))[:n]
    depot = (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n)
    values = [v for v in range(-MOST, MOST + 1) if v]
    demand = [1]
    while sum(demand):
        demand = rng.choices(values, k=n)
    return [depot, *points], [0, *demand]


def check(route, points, demand):
    """답을 검사하고 총 이동 거리(m)를 돌려준다. route는 차고지(0)를 뺀 방문 순서."""
    if sorted(route) != list(range(1, len(points))):
        raise ValueError("모든 대여소를 정확히 한 번씩 들르지 않았습니다")
    load = 0
    for i in route:
        load += demand[i]
        if not 0 <= load <= CAPACITY:
            raise ValueError(f"적재량이 0~{CAPACITY}을 벗어납니다: {load}")
    if load:
        raise ValueError(f"빈 트럭으로 돌아오지 않습니다: {load}")
    path = [0, *route, 0]
    return sum(meters(points[a], points[b]) for a, b in zip(path, path[1:]))


def fits(load, demands):
    """지금 적재량에서 순서대로 싣고 내려도 0~정원인지."""
    for d in demands:
        load += d
        if not 0 <= load <= CAPACITY:
            return False
    return True


def nearest(dist, demand):
    """갈 수 있는 곳 중 가장 가까운 곳부터. MOST가 정원의 절반 이하라 막다른 길은 없다(README)."""
    left, route, here, load = list(range(1, len(demand))), [], 0, 0
    while left:
        here = min((i for i in left if 0 <= load + demand[i] <= CAPACITY), key=lambda i: dist[here][i])
        left.remove(here)
        route.append(here)
        load += demand[here]
    return route


def two_opt(route, dist, demand):
    """구간 하나를 뒤집어 짧아지고 적재량도 지켜지면 바꾼다. 더 없을 때까지 반복한다."""
    path, better = [0, *route, 0], True
    while better:
        better = False
        for i in range(1, len(path) - 2):
            for j in range(i + 1, len(path) - 1):
                a, b, c, d = path[i - 1], path[i], path[j], path[j + 1]
                if dist[a][c] + dist[b][d] >= dist[a][b] + dist[c][d]:
                    continue
                part = path[i:j + 1][::-1]
                if fits(sum(demand[k] for k in path[:i]), [demand[k] for k in part]):
                    path[i:j + 1], better = part, True
    return path[1:-1]


def ortools(dist, demand, seconds):
    """OR-Tools 경로 탐색(GUIDED_LOCAL_SEARCH). 시간 안에 답이 없으면 None."""
    manager = pywrapcp.RoutingIndexManager(len(demand), 1, 0)
    routing = pywrapcp.RoutingModel(manager)
    cost = routing.RegisterTransitCallback(lambda a, b: dist[manager.IndexToNode(a)][manager.IndexToNode(b)])
    routing.SetArcCostEvaluatorOfAllVehicles(cost)
    change = routing.RegisterUnaryTransitCallback(lambda a: demand[manager.IndexToNode(a)])
    routing.AddDimension(change, 0, CAPACITY, True, "load")
    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromMilliseconds(int(seconds * 1000))
    solution = routing.SolveWithParameters(params)
    if not solution:
        return None
    route, index = [], solution.Value(routing.NextVar(routing.Start(0)))
    while not routing.IsEnd(index):
        route.append(manager.IndexToNode(index))
        index = solution.Value(routing.NextVar(index))
    return route


def exact(dist, demand):
    """동적 계획법으로 구한 진짜 최단 경로. 적재량은 들른 곳의 집합만으로 정해진다."""
    n = len(demand) - 1
    best = {(1 << k, k): (dist[0][k + 1], None) for k in range(n) if fits(0, [demand[k + 1]])}
    for seen in range(1, 1 << n):
        load = sum(demand[k + 1] for k in range(n) if seen >> k & 1)
        for last in range(n):
            if (seen, last) not in best:
                continue
            for k in range(n):
                if seen >> k & 1 or not 0 <= load + demand[k + 1] <= CAPACITY:
                    continue
                key, length = (seen | 1 << k, k), best[seen, last][0] + dist[last + 1][k + 1]
                if key not in best or length < best[key][0]:
                    best[key] = (length, last)
    seen = (1 << n) - 1
    last = min((k for k in range(n) if (seen, k) in best), key=lambda k: best[seen, k][0] + dist[k + 1][0])
    route = []
    while last is not None:
        route.append(last + 1)
        seen, last = seen ^ 1 << last, best[seen, last][1]
    return route[::-1]


def solve(method, dist, demand):
    if method == "nearest":
        return nearest(dist, demand)
    if method == "nearest_2opt":
        return two_opt(nearest(dist, demand), dist, demand)
    if method == "exact":
        return exact(dist, demand)
    return ortools(dist, demand, SECONDS[method])


def read(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []


def load_stations(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [(float(r["위도"]), float(r["경도"])) for r in csv.DictReader(f)]


def run(path, limit=None):
    """문제마다 방법을 하나씩 돌려 runs.jsonl에 한 줄씩 쓴다. 이미 있는 줄은 건너뛴다."""
    stations, data = load_stations(path), hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    log = OUT / "runs.jsonl"
    rows = read(log)
    if any(r["data"] != data for r in rows):
        raise SystemExit(f"{log}는 다른 대여소 파일로 만든 결과입니다. 옮기거나 지운 뒤 실행하세요.")
    done = {(r["n"], r["problem"], r["method"]) for r in rows}
    OUT.mkdir(exist_ok=True)
    # 크기를 번갈아 돌아서, 일부만 돌려도 세 크기가 모두 나온다.
    for i, n in [(i, n) for i in range(PROBLEMS) for n in SIZES][:limit]:
        points, demand = problem(stations, n, i)
        dist = [[meters(a, b) for b in points] for a in points]
        for method in METHODS:
            if (n, i, method) in done or (method == "exact" and n != EXACT_SIZE):
                continue
            start = time.perf_counter()
            route = solve(method, dist, demand)
            seconds = round(time.perf_counter() - start, 4)
            row = {"n": n, "problem": i, "method": method, "data": data,
                   "meters": None if route is None else check(route, points, demand),
                   "seconds": seconds, "route": route}
            with log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            print(n, i, method, row["meters"], seconds, flush=True)


def interval(values, seed=0, draws=10000):
    """문제를 다시 뽑아 구한 평균의 95% 구간."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(draws))
    return [round(means[int(draws * q)], 2) for q in (0.025, 0.975)]


def mean(values, digits=2):
    return round(sum(values) / len(values), digits)


def summarize(rows):
    """크기별, 방법별 요약. 답을 못 찾은 문제는 실패로 세고 nearest의 거리를 쓴 것으로 친다(감소율 0)."""
    by = {(r["n"], r["problem"], r["method"]): r for r in rows}
    out = {}
    for n in SIZES:
        # 모든 방법이 끝난 문제만 세어, 방법마다 같은 문제를 비교한다.
        methods = [m for m in METHODS if m != "exact" or n == EXACT_SIZE]
        ids = [i for i in range(PROBLEMS) if all((n, i, m) in by for m in methods)]
        if not ids:
            continue
        out[str(n)] = {"problems": len(ids), "methods": {}}
        base = [by[n, i, "nearest"]["meters"] for i in ids]
        for method in methods:
            got = [by[n, i, method] for i in ids]
            length = [b if r["meters"] is None else r["meters"] for r, b in zip(got, base)]
            cut = [100 * (b - x) / b for b, x in zip(base, length)]
            s = {"km": mean([x / 1000 for x in length]), "reduction_pct": mean(cut), "ci95": interval(cut),
                 "seconds": mean([r["seconds"] for r in got], 4), "failed": sum(r["meters"] is None for r in got)}
            if n == EXACT_SIZE:
                best = [by[n, i, "exact"]["meters"] for i in ids]
                s["over_exact_pct"] = mean([100 * (x - e) / e for x, e in zip(length, best)])
                s["optimal"] = sum(x == e for x, e in zip(length, best))
            out[str(n)]["methods"][method] = s
            if method == "nearest_2opt":
                simple = length
            if method == "ortools_10s":
                cut = [100 * (b - x) / b for b, x in zip(simple, length)]
                s["vs_2opt_pct"], s["vs_2opt_ci95"] = mean(cut), interval(cut)
    return out


def tables(result):
    lines = []
    for n, size in result.items():
        extra = int(n) == EXACT_SIZE
        head = ["방법", "평균 거리(km)", "nearest 대비 감소율 % (95% 구간)", "평균 시간(초)", "실패"]
        head += ["정답보다 긴 정도 %", "정답을 찾은 문제"] if extra else []
        lines += [f"\n대여소 {n}곳, 문제 {size['problems']}개\n", "| " + " | ".join(head) + " |",
                  "| --- |" + " --- |" * (len(head) - 1)]
        for method, s in size["methods"].items():
            row = [method, s["km"], f"{s['reduction_pct']} ({s['ci95'][0]} ~ {s['ci95'][1]})", s["seconds"], s["failed"]]
            row += [s["over_exact_pct"], s["optimal"]] if extra else []
            lines.append("| " + " | ".join(map(str, row)) + " |")
        s = size["methods"]["ortools_10s"]
        lines.append(f"\nortools_10s는 nearest_2opt보다 {s['vs_2opt_pct']}% 짧음 (95% 구간 {s['vs_2opt_ci95'][0]} ~ {s['vs_2opt_ci95'][1]})")
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--stations", type=Path, default=HERE / "stations.csv", help="prepare.py의 결과")
    p.add_argument("--limit", type=int)
    p.add_argument("--summary", action="store_true")
    args = p.parse_args()
    if not args.summary:
        run(args.stations, args.limit)
    result = summarize(read(OUT / "runs.jsonl"))
    OUT.mkdir(exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(tables(result))


if __name__ == "__main__":
    main()
