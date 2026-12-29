"""네 가지 검색. 모두 (pmcid, position) 목록을 관련도 순으로 돌려준다."""
import numpy as np
from neuro_evidence.corpus import store

LIMIT, PER_PAPER = 6, 2
CANDIDATES, RRF_K, RERANK = 100, 60, 50


def cap(ranked, limit=LIMIT, per_paper=PER_PAPER):
    """한 논문이 결과를 채우지 않게 논문마다 per_paper개까지만."""
    out, seen = [], {}
    for pmcid, position in ranked:
        if seen.get(pmcid, 0) < per_paper:
            seen[pmcid] = seen.get(pmcid, 0) + 1
            out.append((pmcid, position))
            if len(out) == limit:
                break
    return out


def rrf(*rankings, k=RRF_K):
    """순위의 역수를 더해 합친다. 점수 단위가 다른 검색을 섞을 수 있다."""
    score = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, 1):
            score[key] = score.get(key, 0) + 1 / (k + rank)
    return sorted(score, key=lambda key: (-score[key], key))


class Search:
    """encode(글 목록) → 길이 1인 벡터 행렬. rerank(질문, 글 목록) → 점수 목록."""

    def __init__(self, db, encode, rerank):
        self.db, self.encode, self.score = db, encode, rerank
        rows = db.execute("SELECT p.pmcid, p.position, a.title, p.text FROM passages p "
                          "JOIN papers a USING(pmcid) ORDER BY p.id").fetchall()
        self.keys = [(r["pmcid"], r["position"]) for r in rows]
        self.text = {k: f"{r['title']}\n{r['text']}" for k, r in zip(self.keys, rows)}
        self.vectors = encode(list(self.text.values()))

    def _keyword(self, q):
        return [(r["pmcid"], r["position"]) for r in store.search(self.db, q, CANDIDATES, per_paper=CANDIDATES)]

    def _vector(self, q):
        near = np.argsort(-(self.vectors @ self.encode([q])[0]), kind="stable")[:CANDIDATES]
        return [self.keys[i] for i in near]

    def _hybrid(self, q):
        return rrf(self._keyword(q), self._vector(q))

    def keyword(self, q):
        return cap(self._keyword(q))

    def vector(self, q):
        return cap(self._vector(q))

    def hybrid(self, q):
        return cap(self._hybrid(q))

    def rerank(self, q):
        keys = self._hybrid(q)[:RERANK]
        scores = self.score(q, [self.text[k] for k in keys])
        return cap([k for _, k in sorted(zip(scores, keys), key=lambda x: (-x[0], x[1]))])
