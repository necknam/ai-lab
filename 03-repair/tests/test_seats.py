import pytest
from seats import assign, best_block, distance, occupancy, parse, runs, take


def test_parse_errors():
    with pytest.raises(ValueError):
        parse(["..", "..."])
    with pytest.raises(ValueError):
        parse(["..x"])


def test_runs():
    assert runs(list("..#. ...")) == [(0, 2), (3, 1), (5, 3)]
    assert runs(list("###")) == []
    assert runs(list("....")) == [(0, 4)]


def test_distance():
    assert distance(0, 2, 1, 5) == 0
    assert distance(0, 0, 2, 5) == 3
    assert distance(2, 2, 1, 5) == 4


def test_best_block_prefers_center_then_front_then_left():
    assert best_block(parse([".....", "....."]), 1) == (0, 2)
    assert best_block(parse(["#####", "....."]), 1) == (1, 2)
    assert best_block(parse(["......"]), 1) == (0, 2)
    assert best_block(parse(["...", "###"]), 3) == (0, 0)
    assert best_block(parse([".#.", ".#."]), 2) is None


def test_far_front_seat_can_lose_to_center_of_next_row():
    assert best_block(parse([".######", "...#..."]), 1) == (1, 2)


def test_front_row_wins_a_tie():
    assert best_block(parse(["#.###", "##.##"]), 1) == (0, 1)


def test_take_checks_every_seat_first():
    g = parse(["..#"])
    with pytest.raises(ValueError):
        take(g, 0, 0, 3)
    assert g == [list("..#")]


def test_assign_in_order():
    assert assign(["....."], [("a", 1), ("b", 2)]) == {"a": [(0, 2)], "b": [(0, 0), (0, 1)]}


def test_assign_splits_with_largest_block_first():
    assert assign([".. ...", "######"], [("a", 5)]) == {"a": [(0, 3), (0, 4), (0, 5), (0, 0), (0, 1)]}


def test_failed_group_leaves_seats_free():
    assert assign([".#.#."], [("a", 3), ("b", 1), ("c", 2)]) == {"a": None, "b": [(0, 2)], "c": [(0, 0), (0, 4)]}


def test_assign_rejects_empty_group():
    with pytest.raises(ValueError):
        assign(["..."], [("a", 0)])


def test_occupancy():
    assert occupancy(["#. .", "## ."]) == 50.0
    assert occupancy(["#.."]) == 33.3
    assert occupancy(["  "]) == 0.0
