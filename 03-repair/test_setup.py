"""문제 모음과 검사 자체를 시험한다."""
import collections

import pytest
from bugs import BUGS, cases, original, plant
from check import hidden, problem, visible
from run import code_in


@pytest.mark.parametrize("module", BUGS)
def test_original_passes_both_checks(module):
    assert visible(module, original(module))[0]
    assert hidden(module, original(module))


@pytest.mark.parametrize("module, n", [(m, n) for m in BUGS for n in range(10)])
def test_each_bug_is_caught_by_both_checks(module, n):
    passed, failed, _ = visible(module, plant(module, [n]))
    assert not passed and failed
    assert not hidden(module, plant(module, [n]))


def test_cases_are_balanced():
    cs = cases()
    assert len(cs) == 40 and cs == cases()
    used = collections.Counter((c["module"], b) for c in cs for b in c["bugs"])
    assert set(used.values()) == {3} and len(used) == 40
    for c in cs:
        assert not visible(c["module"], plant(c["module"], c["bugs"]))[0]


@pytest.mark.parametrize("code", ["import os", "open('x')", "().__class__", "def f(:"])
def test_unsafe_code_is_not_run(code):
    assert problem(code)


def test_code_in():
    assert code_in("설명\n```python\na = 1\n```\n끝") == "a = 1\n"
    assert code_in("```py\na\n```\n```python\nb\n```") == "b\n"
    assert code_in("코드 없음") == ""
