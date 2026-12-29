"""근무표. 시각은 한 주의 월요일 0시부터 지난 시간(0~167)."""

DAY = 24


def overlaps(a, b):
    """[시작, 끝) 두 근무가 겹치는지. 맞닿은 것은 겹치지 않는다."""
    return a[0] < b[1] and b[0] < a[1]


def rest_ok(shifts, new, min_rest):
    """다른 근무와 min_rest시간 이상 떨어져 있는지."""
    return all(new[0] - s[1] >= min_rest or s[0] - new[1] >= min_rest for s in shifts)


def merge(shifts):
    """맞닿거나 겹친 근무를 합친다."""
    out = []
    for start, end in sorted(shifts):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def streak(shifts):
    """근무를 시작한 날이 며칠 이어지는지 가장 긴 것."""
    days = sorted({s // DAY for s, _ in shifts})
    best = run = 0
    for i, d in enumerate(days):
        run = run + 1 if i and d == days[i - 1] + 1 else 1
        best = max(best, run)
    return best


def pay(shifts, wage):
    """주급.

    - 22시부터 6시까지는 시간마다 50% 더
    - 한 주 40시간을 넘은 시간(시간 순서로 셈)은 50% 더
    - 두 가지가 겹치면 100% 더
    """
    total = worked = 0
    for start, end in merge(shifts):
        for hour in range(start, end):
            rate = 2
            if hour % DAY >= 22 or hour % DAY < 6:
                rate += 1
            if worked >= 40:
                rate += 1
            total += wage * rate
            worked += 1
    return total / 2


def schedule(slots, people, min_rest=11, max_hours=40, max_days=5):
    """근무 시간대마다 한 명씩 배정한다.

    slots: [(시작, 끝, 필요한 기술)], people: {이름: {"skills": 집합, "off": 쉬는 요일 집합(0=월)}}
    지금까지 일한 시간이 가장 적은 사람부터, 같으면 이름순. 맡을 사람이 없으면 None.
    """
    given = {name: [] for name in people}
    result = []
    for start, end, skill in sorted(slots):
        options = []
        for name, info in people.items():
            hours = sum(e - s for s, e in given[name])
            if skill not in info["skills"] or start // DAY in info["off"]:
                continue
            if (end - 1) // DAY in info["off"]:
                continue
            if hours + end - start > max_hours or not rest_ok(given[name], (start, end), min_rest):
                continue
            if streak(given[name] + [(start, end)]) > max_days:
                continue
            options.append((hours, name))
        chosen = min(options)[1] if options else None
        if chosen:
            given[chosen].append((start, end))
        result.append((start, end, chosen))
    return result


def gaps(shifts, open_hour, close_hour):
    """영업 시간 중 아무도 없는 시간대. 하루 단위로 7일을 본다."""
    out, covered = [], merge(shifts)
    for day in range(7):
        now, close = day * DAY + open_hour, day * DAY + close_hour
        for start, end in covered:
            if end <= now or start >= close:
                continue
            if start > now:
                out.append((now, start))
            now = max(now, end)
        if now < close:
            out.append((now, close))
    return out
