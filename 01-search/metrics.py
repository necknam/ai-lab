import random


def score(found, gold):
    """found: 검색 결과 순서대로 (pmcid, position). gold: 정답 문단."""
    papers = {p for p, _ in gold}
    first = next((i for i, k in enumerate(found, 1) if k in gold), None)
    return {"recall": sum(k in found for k in gold) / len(gold),
            "paper": len(papers & {p for p, _ in found}) / len(papers),
            "mrr": 1 / first if first else 0.0}


def difference(new, old, draws=10000, seed=0):
    """같은 질문끼리 짝지은 평균 차이와 95% 구간."""
    d, rng = [a - b for a, b in zip(new, old, strict=True)], random.Random(seed)
    means = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(draws))
    return {"diff": sum(d) / len(d), "ci95": [means[int(draws * .025)], means[int(draws * .975)]]}
