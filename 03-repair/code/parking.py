"""주차 요금 계산. 시각은 '들어온 날 0시부터 지난 분'으로 적는다."""

FREE_MINUTES = 10
UNIT = 10
DAY = 24 * 60
RATES = {"day": 500, "night": 200}
DAILY_CAP = {"small": 15000, "large": 22000}
NIGHT_START, NIGHT_END = 21 * 60, 7 * 60


def is_night(minute):
    """21시부터 다음 날 7시 전까지가 밤이다."""
    m = minute % DAY
    return m >= NIGHT_START or m < NIGHT_END


def unit_fee(start, size):
    """start에 시작하는 10분 한 단위의 요금. 큰 차는 1.5배."""
    fee = RATES["night"] if is_night(start) else RATES["day"]
    return fee * 3 // 2 if size == "large" else fee


def split_days(start, end):
    """[start, end)를 자정마다 나눈다."""
    out = []
    while start < end:
        stop = min(end, (start // DAY + 1) * DAY)
        out.append((start, stop))
        start = stop
    return out


def fee(start, end, size="small", discount_minutes=0):
    """총 요금.

    - 머문 시간이 10분 이하면 무료
    - 할인 시간은 앞에서부터 뺀다
    - 10분 단위로 올림하고, 단위가 시작한 시각의 요금을 쓴다
    - 하루(자정 기준) 요금은 하루 상한을 넘지 않는다
    """
    if end < start:
        raise ValueError("나간 시각이 들어온 시각보다 빠릅니다")
    if size not in DAILY_CAP:
        raise ValueError(f"모르는 차 크기: {size}")
    if end - start <= FREE_MINUTES:
        return 0
    total = 0
    for a, b in split_days(start + discount_minutes, end):
        day_total = 0
        while a < b:
            day_total += unit_fee(a, size)
            a += UNIT
        total += min(day_total, DAILY_CAP[size])
    return total


def receipt(visits):
    """(차 번호, 들어온 시각, 나간 시각, 크기) 목록 → 차 번호별 합계. 0원인 차는 뺀다. 큰 금액부터, 같으면 번호순."""
    totals = {}
    for plate, start, end, size in visits:
        totals[plate] = totals.get(plate, 0) + fee(start, end, size)
    rows = [(p, t) for p, t in totals.items() if t > 0]
    return sorted(rows, key=lambda r: (-r[1], r[0]))
