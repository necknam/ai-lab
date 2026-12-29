"""숨긴 검사: 고친 코드와 원래 코드에 같은 무작위 입력을 넣고 결과가 모두 같은지 본다.

사용법: python -I hidden.py <원래 파일> <고친 파일>. 같으면 종료 코드 0.
"""
import importlib.util
import random
import sys
from pathlib import Path


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def attempt(f):
    try:
        return "ok", f()
    except Exception as e:
        return "error", type(e).__name__, getattr(e, "item", None), getattr(e, "missing", None)


def parking(m, r):
    start = r.randrange(0, 3000)
    end = start + r.choice([r.randrange(-5, 25), r.randrange(0, 400), r.randrange(0, 4000)])
    minute, size, off = r.randrange(0, 4400), r.choice(["small", "large", "bus"]), r.choice([0, 0, 30, 60, 90])
    visits = [(r.choice("ABCD"), s := r.randrange(0, 2000), s + r.randrange(0, 200), r.choice(["small", "large"]))
              for _ in range(r.randrange(0, 7))]
    edge = r.choice([420, 1260]) + r.choice([-1, 0, 1]) + 1440 * r.randrange(3)
    return [attempt(lambda: m.is_night(minute)), attempt(lambda: m.is_night(edge)),
            attempt(lambda: m.unit_fee(minute, r_size)) if (r_size := size) != "bus" else None,
            attempt(lambda: m.split_days(start, end)),
            attempt(lambda: m.fee(start, end, size, off)), attempt(lambda: m.receipt(visits))]


def seats(m, r):
    width = r.randrange(1, 9)
    rows = ["".join(r.choice("....## ") for _ in range(width)) for _ in range(r.randrange(1, 5))]
    groups = [(n, r.choice([1, 1, 2, 2, 3, 4, 5, 0]) if r.random() < .3 else r.randrange(1, 6)) for n in "abcd"]
    size = r.randrange(1, 5)
    return [attempt(lambda: m.runs(list(rows[0]))), attempt(lambda: m.best_block(m.parse(rows), size)),
            attempt(lambda: m.distance(size, 1, size, width)), attempt(lambda: m.assign(rows, groups)),
            attempt(lambda: m.occupancy(rows))]


def stock(m, r):
    w, out, day = m.Warehouse({"a": 4, "b": 6}), [], 0
    for step in range(25):
        item, n, k = r.choice("ab"), r.randrange(1, 8), r.randrange(8)
        expires, cost, order = day + r.randrange(0, 6), r.choice([5, 7]), r.randrange(6)
        other, pack = {"a": r.randrange(1, 5), "b": r.randrange(1, 5)}, r.choice([1, 4])
        if k <= 2:
            out.append(attempt(lambda: w.receive(item, n, expires, cost)))
        elif k == 3:
            out.append(attempt(lambda: w.reserve(order, other, day)))
        elif k == 4:
            out.append(attempt(lambda: w.ship(order, day)))
        elif k == 5:
            out.append(attempt(lambda: w.cancel(order)))
        elif k == 6:
            out.append(attempt(lambda: w.discard(day)))
        else:
            day += 1
        out.append(attempt(lambda: (w.on_hand(item, day), w.held(item), w.available(item, day), w.reorder(day, pack))))
    return out


def shifts(m, r):
    def some(n, low=1, high=12):
        return [(s := r.randrange(0, 160), min(168, s + r.randrange(low, high))) for _ in range(n)]
    a, b = some(2)
    b = r.choice([b, (a[1], a[1] + 3)])
    given, new, rest = some(3), some(1)[0], r.choice([8, 11])
    given = r.choice([given, [(new[0] - rest - 4, new[0] - rest)]])
    many = some(r.randrange(0, 12))
    people = {n: {"skills": set(r.sample("ck", r.randrange(1, 3))), "off": set(r.sample(range(7), 2))} for n in "xyz"}
    slots = [(s, e, r.choice("ck")) for s, e in some(12) + [(d * 24 + 18, d * 24 + 24) for d in range(0, 7, 2)]]
    slots = list(dict.fromkeys(slots))
    return [attempt(lambda: m.overlaps(a, b)), attempt(lambda: m.rest_ok(given, new, rest)),
            attempt(lambda: m.merge(many)), attempt(lambda: m.streak(many)), attempt(lambda: m.pay(many, 100)),
            attempt(lambda: m.schedule(slots, people)), attempt(lambda: m.gaps(many, 9, 18))]


if __name__ == "__main__":
    good, new = Path(sys.argv[1]), Path(sys.argv[2])
    check = globals()[good.stem]
    a, b = load(good, "good"), load(new, "new")
    for seed in range(400):
        if check(a, random.Random(seed)) != check(b, random.Random(seed)):
            sys.exit(f"{seed}번 입력에서 결과가 다름")
