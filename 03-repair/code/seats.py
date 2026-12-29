"""좌석 배정. 자리는 줄마다 문자열로 적는다: '.' 빈자리, '#' 찬 자리, ' ' 통로."""


def parse(rows):
    """줄 목록을 바꿀 수 있는 표로. 줄의 길이는 모두 같아야 한다."""
    if len({len(r) for r in rows}) > 1:
        raise ValueError("줄의 길이가 다릅니다")
    if any(c not in ".# " for r in rows for c in r):
        raise ValueError("모르는 글자가 있습니다")
    return [list(r) for r in rows]


def runs(row):
    """이어진 빈자리 묶음의 (시작, 길이). 통로와 찬 자리에서 끊긴다."""
    out, start = [], None
    for i, c in enumerate(row + ["#"]):
        if c == "." and start is None:
            start = i
        elif c != "." and start is not None:
            out.append((start, i - start))
            start = None
    return out


def distance(row, start, size, width):
    """묶음의 가운데가 줄의 가운데에서 떨어진 정도(두 배 값이라 정수)."""
    return abs((2 * start + size - 1) - (width - 1)) + 2 * row


def best_block(grid, size):
    """size명이 나란히 앉을 가장 좋은 자리 (줄, 시작).

    가운데에 가깝고 앞줄일수록 좋다. 점수가 같으면 앞줄, 그다음 왼쪽.
    """
    best = None
    for r, row in enumerate(grid):
        for start, length in runs(row):
            for s in range(start, start + length - size + 1):
                key = (distance(r, s, size, len(row)), r, s)
                if best is None or key < best:
                    best = key
    return None if best is None else best[1:]


def take(grid, row, start, size):
    for i in range(start, start + size):
        if grid[row][i] != ".":
            raise ValueError("빈자리가 아닙니다")
    for i in range(start, start + size):
        grid[row][i] = "#"


def assign(rows, groups):
    """(이름, 인원) 순서대로 배정한다. 이름 → 자리 목록 [(줄, 칸), ...].

    나란히 앉을 곳이 없으면 두 묶음으로 나눈다: 앉을 수 있는 가장 큰 묶음을 먼저 잡고 나머지를 잡는다.
    두 묶음으로도 안 되면 None이고, 자리를 차지하지 않는다.
    """
    grid, out = parse(rows), {}
    for name, size in groups:
        if size < 1:
            raise ValueError("인원은 1명 이상이어야 합니다")
        spot = best_block(grid, size)
        if spot:
            take(grid, *spot, size)
            out[name] = [(spot[0], spot[1] + i) for i in range(size)]
            continue
        out[name] = split(grid, size)
    return out


def split(grid, size):
    for first in range(size - 1, 0, -1):
        a = best_block(grid, first)
        if a is None:
            continue
        take(grid, *a, first)
        b = best_block(grid, size - first)
        if b is not None:
            take(grid, *b, size - first)
            return [(a[0], a[1] + i) for i in range(first)] + [(b[0], b[1] + i) for i in range(size - first)]
        for i in range(first):
            grid[a[0]][a[1] + i] = "."
        return None
    return None


def occupancy(rows):
    """찬 자리의 비율(%), 소수 첫째 자리까지. 통로는 세지 않는다."""
    cells = [c for r in parse(rows) for c in r if c != " "]
    return round(100 * cells.count("#") / len(cells), 1) if cells else 0.0
