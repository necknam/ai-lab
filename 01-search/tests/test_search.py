import sys
from pathlib import Path

import numpy as np
import pytest
from neuro_evidence.corpus import store

sys.path.insert(0, str(Path(__file__).parents[1]))
from metrics import difference, score  # noqa: E402
from run import evaluate, summarize  # noqa: E402
from search import Search, cap, rrf  # noqa: E402

WORDS = ["sleep", "amyloid", "ketamine", "수면"]


def encode(texts):
    v = np.array([[t.lower().count(w) for w in WORDS] for t in texts], float) + 1e-6
    v[:, 0] += v[:, 3]  # '수면'과 sleep을 같은 뜻으로 보는 가짜 모델
    v[:, 3] = 0
    return v / np.linalg.norm(v, axis=1, keepdims=True)


@pytest.fixture
def search():
    db = store.create(":memory:")
    for pmcid, text in (("P1", "Poor sleep was common."), ("P2", "Ketamine acted fast."), ("P3", "Amyloid rose.")):
        db.execute("INSERT INTO papers VALUES(?,?,?,?,?,?,?,?,?)", (pmcid, "T", "", 2020, "d", "", "", "CC0", ""))
        cur = db.execute("INSERT INTO passages(pmcid,position,section,text) VALUES(?,0,'',?)", (pmcid, text))
        db.execute("INSERT INTO passages_fts(rowid,title,text) VALUES(?,'T',?)", (cur.lastrowid, text))
    return Search(db, encode, lambda q, texts: [t.count("fast") for t in texts])


def test_cap_keeps_order_and_limits_each_paper():
    assert cap([("A", 1), ("A", 2), ("A", 3), ("B", 1)], limit=3) == [("A", 1), ("A", 2), ("B", 1)]


def test_rrf_prefers_what_both_found():
    assert rrf(["x", "both"], ["y", "both"])[0] == "both"


def test_keyword_misses_korean_but_vector_finds_it(search):
    assert search.keyword("수면") == []
    assert search.vector("수면")[0] == ("P1", 0)
    assert search.hybrid("수면")[0] == ("P1", 0)


def test_rerank_uses_reranker_order(search):
    assert search.rerank("sleep")[0] == ("P2", 0)


def test_score():
    s = score([("A", 1), ("B", 2)], {("B", 2), ("C", 3)})
    assert s == {"recall": .5, "paper": .5, "mrr": .5}
    assert score([], {("A", 1)})["mrr"] == 0


def test_difference_is_paired():
    assert difference([1, 1, 0], [0, 0, -1]) == {"diff": 1.0, "ci95": [1.0, 1.0]}


def test_summary(search):
    q = {"question_id": "q", "question": "sleep", "question_ko": "수면", "gold": {("P1", 0)}}
    out = summarize(evaluate(search, {"new": [q]}))
    assert out["new-en"]["methods"]["keyword"]["recall"] == 1
    assert out["new-ko"]["methods"]["keyword"]["recall"] == 0
    assert out["new-ko"]["recall_difference"]["vector - keyword"]["diff"] == 1
