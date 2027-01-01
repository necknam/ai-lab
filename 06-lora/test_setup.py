"""모델 없이 확인한다: 자료가 섞이지 않는지, 채점이 맞는지, 비용 한도가 지켜지는지."""
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

import api
from data import LABELS, SIZES, balanced, few_shot, load, exam_rows
from score import macro_f1


def test_no_leak():
    titles = {r[1] for r in exam_rows()}
    assert len({r[0] for r in exam_rows()}) == 1000
    assert not titles & {r[1] for r in load("train")}


def test_balanced():
    for size in SIZES:
        rows = balanced(load("train"), size, 0)
        assert set(Counter(r[2] for r in rows).values()) == {size // len(LABELS)} and len({r[0] for r in rows}) == size
    assert len(few_shot()) == 14


def test_macro_f1():
    truth = np.array([0, 0, 1, 2, 3, 4, 5, 6])
    assert macro_f1(truth, truth) == 1
    # 0번: 정답 2, 고른 것 1, 맞은 것 1 → 2/3. 1번: 정답 1, 고른 것 2, 맞은 것 1 → 2/3. 나머지는 1
    assert macro_f1(truth, np.array([0, 1, 1, 2, 3, 4, 5, 6])) == pytest.approx((2 / 3 * 2 + 5) / 7)
    assert macro_f1(truth, np.full(8, -1)) == 0
    # 두 번 뽑힌 것과 줄을 두 번 쓴 것이 같아야 한다
    p, w = np.array([0, 1, 1, 2, 3, 4, 0, 6]), np.array([2, 1, 0, 1, 1, 1, 3, 1])
    assert macro_f1(truth, p, w) == pytest.approx(macro_f1(np.repeat(truth, w), np.repeat(p, w)))


def fake(answer):
    usage = SimpleNamespace(input_tokens=300, output_tokens=50)
    reply = SimpleNamespace(usage=usage, output_text=answer, status="completed", model="x")
    return SimpleNamespace(responses=SimpleNamespace(create=lambda **k: reply))


def test_api_answer_and_budget():
    budget = api.Budget(0)
    assert api.ask(fake(" 3 "), budget, "big_few", "g", "제목")["pred"] == 2
    assert api.ask(fake("3번 사회"), budget, "big_prompt", "g", "제목")["pred"] == -1
    assert budget.held == pytest.approx(0) and budget.spent == pytest.approx(2 * 55e-6)
    with pytest.raises(RuntimeError):
        api.ask(fake("1"), api.Budget(api.MAX_USD - 1e-5), "big_prompt", "g", "제목")
