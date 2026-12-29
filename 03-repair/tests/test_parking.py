import pytest
from parking import fee, is_night, receipt, split_days, unit_fee

H = 60


@pytest.mark.parametrize("minute, night", [(0, True), (7 * H - 1, True), (7 * H, False), (21 * H - 1, False),
                                           (21 * H, True), (24 * H + 7 * H, False), (24 * H + 6 * H, True)])
def test_night_boundaries(minute, night):
    assert is_night(minute) is night


def test_unit_fee_by_size():
    assert [unit_fee(8 * H, s) for s in ("small", "large")] == [500, 750]
    assert [unit_fee(22 * H, s) for s in ("small", "large")] == [200, 300]


def test_split_days():
    assert split_days(100, 200) == [(100, 200)]
    assert split_days(1400, 3000) == [(1400, 1440), (1440, 2880), (2880, 3000)]
    assert split_days(1440, 1440) == []


def test_free_time():
    assert fee(600, 600) == 0
    assert fee(600, 610) == 0
    assert fee(600, 611) == 1000


def test_rounds_up_to_unit():
    assert fee(600, 660) == 3000
    assert fee(600, 661) == 3500


def test_unit_uses_rate_at_its_start():
    assert fee(20 * H + 55, 21 * H + 15) == 500 + 200


def test_discount_is_taken_from_the_front():
    assert fee(20 * H, 22 * H, discount_minutes=60) == 6 * 200
    assert fee(600, 660, discount_minutes=60) == 0
    assert fee(600, 660, discount_minutes=90) == 0


def test_daily_cap_applies_to_each_day():
    assert fee(8 * H, 20 * H) == 15000
    assert fee(8 * H, 20 * H, "large") == 22000
    assert fee(8 * H, 24 * H + 1 * H) == 15000 + 6 * 200


def test_errors():
    with pytest.raises(ValueError):
        fee(20, 10)
    with pytest.raises(ValueError):
        fee(0, 100, "bus")


def test_receipt():
    v = [("B", 600, 660, "small"), ("A", 600, 660, "small"), ("C", 600, 605, "small"),
         ("D", 600, 660, "large"), ("A", 700, 720, "small")]
    assert receipt(v) == [("D", 4500), ("A", 4000), ("B", 3000)]
