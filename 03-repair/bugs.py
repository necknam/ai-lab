"""코드마다 넣을 버그 10개와, 버그 3개씩 묶은 문제 40개."""
import random
from pathlib import Path

HERE = Path(__file__).parent

BUGS = {
    "parking": [
        ("m >= NIGHT_START or", "m > NIGHT_START or"),
        ("m < NIGHT_END", "m <= NIGHT_END"),
        ("m = minute % DAY", "m = minute"),
        ("fee * 3 // 2", "fee * 2"),
        ("(start // DAY + 1) * DAY", "start + DAY"),
        ("end - start <= FREE_MINUTES", "end - start < FREE_MINUTES"),
        ("split_days(start + discount_minutes, end)", "split_days(start, end - discount_minutes)"),
        ("total += min(day_total, DAILY_CAP[size])", 'total += min(day_total, DAILY_CAP["small"])'),
        ("totals.get(plate, 0) + fee", "fee"),
        ("(-r[1], r[0])", "(r[1], r[0])"),
    ],
    "seats": [
        ('row + ["#"]', "row"),
        ('elif c != "." and start', 'elif c == "#" and start'),
        ("(2 * start + size - 1)", "(2 * start + size)"),
        ("+ 2 * row", "+ row"),
        ("start + length - size + 1", "start + length - size"),
        ("(distance(r, s, size, len(row)), r, s)", "(r, distance(r, s, size, len(row)), s)"),
        ("range(size - 1, 0, -1)", "range(1, size)"),
        ('grid[a[0]][a[1] + i] = "."', 'grid[a[0]][a[1] + i] = "#"'),
        ("if c != \" \"]", "]"),
        ("if size < 1:", "if size < 0:"),
    ],
    "stock": [
        ("lot[0] == expires and lot[2] == cost", "lot[0] == expires"),
        ("lots.sort(key=lambda lot: (lot[0], lot[2]))", "lots.sort(key=lambda lot: (lot[2], lot[0]))"),
        ("if expires >= today)", "if expires > today)"),
        ("max(0, self.on_hand(item, today) - self.held(item))", "self.on_hand(item, today)"),
        ("raise Shortage(item, count - free)", "raise Shortage(item, count)"),
        ("return self.reserved.pop(order_id, None) is not None", "return self.reserved.get(order_id) is not None"),
        ("if lot[0] < today:\n                    continue", "if lot[0] < today:\n                    break"),
        ("total += used * lot[2]", "total += count * lot[2]"),
        ("old = [lot for lot in lots if lot[0] < today]", "old = [lot for lot in lots if lot[0] <= today]"),
        ("need = level * 2 - free", "need = level - free"),
    ],
    "shifts": [
        ("a[0] < b[1] and b[0] < a[1]", "a[0] <= b[1] and b[0] <= a[1]"),
        ("new[0] - s[1] >= min_rest or", "new[0] - s[1] > min_rest or"),
        ("max(out[-1][1], end)", "end"),
        ("d == days[i - 1] + 1 else 1", "d == days[i - 1] + 1 else 0"),
        ("hour % DAY < 6", "hour % DAY <= 6"),
        ("if worked >= 40", "if worked > 40"),
        ("(end - 1) // DAY in", "end // DAY in"),
        ("options.append((hours, name))", "options.append((-hours, name))"),
        ("out.append((now, start))", "out.append((now, end))"),
        ("        if now < close:\n            out.append((now, close))\n    return", "    if now < close:\n        out.append((now, close))\n    return"),
    ],
}


def original(module):
    return (HERE / "code" / f"{module}.py").read_text("utf-8")


def plant(module, numbers):
    code = original(module)
    for n in numbers:
        old, new = BUGS[module][n]
        if code.count(old) != 1:
            raise ValueError(f"{module} {n}번 버그를 넣을 곳이 하나가 아닙니다")
        code = code.replace(old, new)
    return code


def cases(per_module=10, bugs=3, seed=3):
    """모듈마다 버그가 세 번씩 고르게 쓰이는 서로 다른 묶음."""
    rng, out = random.Random(seed), []
    for module in BUGS:
        while True:
            pool = [n for n in range(len(BUGS[module])) for _ in range(per_module * bugs // len(BUGS[module]))]
            rng.shuffle(pool)
            groups = [tuple(sorted(pool[i:i + bugs])) for i in range(0, len(pool), bugs)]
            if all(len(set(g)) == bugs for g in groups) and len(set(groups)) == per_module:
                break
        out += [{"id": f"{module}-{i:02d}", "module": module, "bugs": g} for i, g in enumerate(groups)]
    return out
