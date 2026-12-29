import pytest
from stock import Shortage, Warehouse


def make():
    w = Warehouse({"milk": 5, "egg": 3})
    w.receive("milk", 4, 10, 100)
    w.receive("milk", 6, 5, 90)
    w.receive("egg", 3, 20, 30)
    return w


def test_receive_sorts_and_merges():
    w = make()
    w.receive("milk", 1, 10, 100)
    w.receive("milk", 2, 10, 80)
    assert w.lots["milk"] == [[5, 6, 90], [10, 2, 80], [10, 5, 100]]
    with pytest.raises(ValueError):
        w.receive("milk", 0, 10, 100)


def test_on_hand_includes_the_last_day():
    w = make()
    assert [w.on_hand("milk", d) for d in (5, 6, 10, 11)] == [10, 4, 4, 0]
    assert w.on_hand("tea", 1) == 0


def test_reserve_holds_stock():
    w = make()
    w.reserve(1, {"milk": 7}, 5)
    assert w.held("milk") == 7 and w.available("milk", 5) == 3
    assert w.available("milk", 6) == 0
    with pytest.raises(ValueError):
        w.reserve(1, {"egg": 1}, 5)


def test_reserve_is_all_or_nothing():
    w = make()
    with pytest.raises(Shortage) as e:
        w.reserve(1, {"egg": 3, "milk": 12}, 5)
    assert (e.value.item, e.value.missing) == ("milk", 2)
    assert w.held("egg") == 0
    w.reserve(1, {"egg": 3, "milk": 10}, 5)


def test_cancel():
    w = make()
    w.reserve(1, {"egg": 1}, 5)
    assert w.cancel(1) is True and w.cancel(1) is False
    assert w.available("egg", 5) == 3


def test_ship_uses_the_nearest_date_first():
    w = make()
    w.reserve(1, {"milk": 7, "egg": 1}, 5)
    assert w.ship(1, 5) == 6 * 90 + 100 + 30
    assert w.lots == {"milk": [[10, 3, 100]], "egg": [[20, 2, 30]]}
    assert w.held("milk") == 0


def test_ship_skips_expired():
    w = make()
    w.reserve(1, {"milk": 3}, 5)
    assert w.ship(1, 6) == 300
    assert w.lots["milk"] == [[5, 6, 90], [10, 1, 100]]


def test_ship_fails_without_losing_the_order():
    w = make()
    w.reserve(1, {"egg": 1, "milk": 8}, 5)
    with pytest.raises(Shortage) as e:
        w.ship(1, 6)
    assert e.value.missing == 4
    assert w.held("milk") == 8 and w.on_hand("egg", 6) == 3


def test_discard():
    w = make()
    assert w.discard(5) == {}
    assert w.discard(6) == {"milk": (6, 540)}
    assert w.lots["milk"] == [[10, 4, 100]]


def test_reorder():
    w = make()
    assert w.reorder(5) == {}
    assert w.reorder(6) == {"milk": 6}
    assert w.reorder(6, pack=4) == {"milk": 8}
    assert w.reorder(21, pack=5) == {"milk": 10, "egg": 10}
