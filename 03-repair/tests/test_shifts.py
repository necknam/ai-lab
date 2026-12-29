from shifts import gaps, merge, overlaps, pay, rest_ok, schedule, streak

ANY = {"skills": {"c"}, "off": set()}


def test_overlaps():
    assert overlaps((0, 5), (4, 6)) and overlaps((4, 6), (0, 5))
    assert not overlaps((0, 5), (5, 6)) and not overlaps((5, 6), (0, 5))


def test_rest_ok():
    assert rest_ok([(9, 17)], (28, 36), 11)
    assert not rest_ok([(9, 17)], (27, 36), 11)
    assert rest_ok([(30, 38)], (9, 19), 11)
    assert not rest_ok([(30, 38)], (9, 20), 11)
    assert rest_ok([], (0, 1), 11)


def test_merge():
    assert merge([(5, 8), (1, 3), (3, 4), (6, 7)]) == [(1, 4), (5, 8)]


def test_streak():
    assert streak([]) == 0
    assert streak([(9, 17), (10, 12), (33, 40), (81, 90)]) == 2
    assert streak([(9, 17), (57, 60), (81, 90), (105, 110)]) == 3


def test_pay_day_and_night():
    assert pay([(9, 17)], 100) == 800
    assert pay([(20, 24)], 100) == 200 + 300
    assert pay([(5, 7)], 100) == 150 + 100
    assert pay([(9, 12), (11, 13)], 100) == 400


def test_pay_overtime():
    week = [(d * 24 + 9, d * 24 + 17) for d in range(5)]
    assert pay(week, 100) == 4000
    assert pay(week + [(5 * 24 + 9, 5 * 24 + 11)], 100) == 4300
    assert pay(week + [(5 * 24 + 21, 5 * 24 + 23)], 100) == 4000 + 150 + 200


def test_schedule_balances_hours_then_name():
    slots = [(9, 17, "c"), (33, 41, "c"), (57, 65, "c")]
    assert schedule(slots, {"b": ANY, "a": ANY}) == [(9, 17, "a"), (33, 41, "b"), (57, 65, "a")]


def test_schedule_respects_skill_and_days_off():
    people = {"a": {"skills": {"k"}, "off": set()}, "b": {"skills": {"c"}, "off": {1}}}
    assert schedule([(33, 41, "c"), (9, 17, "c"), (20, 26, "c")], people) == [
        (9, 17, "b"), (20, 26, None), (33, 41, None)]


def test_schedule_checks_the_day_a_shift_ends():
    people = {"b": {"skills": {"c"}, "off": {1}}}
    assert schedule([(18, 24, "c")], people) == [(18, 24, "b")]
    assert schedule([(18, 25, "c")], people) == [(18, 25, None)]


def test_schedule_limits():
    daily = [(d * 24 + 9, d * 24 + 17, "c") for d in range(6)]
    assert [n for *_, n in schedule(daily, {"a": ANY})] == ["a"] * 5 + [None]
    short = [(d * 24 + 9, d * 24 + 10, "c") for d in range(6)]
    assert [n for *_, n in schedule(short, {"a": ANY})] == ["a"] * 5 + [None]
    assert [n for *_, n in schedule(short, {"a": ANY}, max_days=6)] == ["a"] * 6
    assert schedule([(0, 8, "c"), (12, 20, "c")], {"a": ANY})[1][2] is None


def test_gaps():
    full = [(d * 24 + 9, d * 24 + 18) for d in range(1, 7)]
    assert gaps(full + [(8, 10), (12, 15)], 9, 18) == [(10, 12), (15, 18)]
    assert gaps(full, 9, 18) == [(9, 18)]
    assert gaps(full + [(9, 18)], 9, 18) == []
    assert gaps(full + [(18, 20), (9, 17)], 9, 18) == [(17, 18)]
