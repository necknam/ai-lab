"""네 검색을 두 질문 묶음, 두 언어로 비교해 results/에 저장한다."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
from neuro_evidence.corpus import store

from metrics import difference, score
from search import Search

HERE = Path(__file__).parent
METHODS = ("keyword", "vector", "hybrid", "rerank")
COMPARE = (("vector", "keyword"), ("hybrid", "keyword"), ("rerank", "hybrid"))
EMBED, RERANKER = "BAAI/bge-m3", "BAAI/bge-reranker-v2-m3"


def read(path):
    return [json.loads(x) for x in path.read_text("utf-8").splitlines()]


def load_questions(nea):
    gold = {}
    for e in read(nea / "data/questions/test_evidence.jsonl"):
        if "quote" in e:
            gold.setdefault(e["question_id"], set()).add((e["pmcid"], e["position"]))
    old = [{**q, "gold": gold[q["question_id"]]} for q in read(nea / "data/questions/test.jsonl") if q["answerable"]]
    new = [{**q, "gold": {(q["pmcid"], q["position"])}} for q in read(HERE / "data/new_questions.jsonl") if not q["skip"]]
    return {"new": new, "old": old}


def models():
    """모델과 그 버전(커밋). 다시 실행할 때 같은 것을 썼는지 확인한다."""
    from huggingface_hub import snapshot_download
    from sentence_transformers import CrossEncoder, SentenceTransformer
    paths = {m: Path(snapshot_download(m, ignore_patterns=["onnx/*", "*.onnx*", "imgs/*", "assets/*"]))
             for m in (EMBED, RERANKER)}
    embed, rerank = SentenceTransformer(str(paths[EMBED])), CrossEncoder(str(paths[RERANKER]), max_length=1024)
    embed.max_seq_length = 1024
    encode = lambda texts: embed.encode(texts, batch_size=16, normalize_embeddings=True)  # noqa: E731
    score_ = lambda q, texts: rerank.predict([(q, t) for t in texts], batch_size=16)  # noqa: E731
    return encode, score_, {m: p.name for m, p in paths.items()} | {"device": str(embed.device)}


def evaluate(search, sets):
    rows = []
    for name, questions in sets.items():
        for lang, field in (("en", "question"), ("ko", "question_ko")):
            for q in questions:
                for method in METHODS:
                    start = time.perf_counter()
                    found = getattr(search, method)(q[field])
                    seconds = time.perf_counter() - start
                    rows.append({"set": name, "lang": lang, "question_id": q["question_id"], "method": method,
                                 "found": found, **score(found, q["gold"]), "seconds": seconds})
    return rows


def summarize(rows):
    out = {}
    for name, lang in dict.fromkeys((r["set"], r["lang"]) for r in rows):
        part = {m: [r for r in rows if (r["set"], r["lang"], r["method"]) == (name, lang, m)] for m in METHODS}
        mean = {m: {"questions": len(v), **{k: float(np.mean([r[k] for r in v])) for k in ("recall", "paper", "mrr")},
                    "ms": float(np.median([r["seconds"] for r in v]) * 1000)} for m, v in part.items()}
        diff = {f"{a} - {b}": difference([r["recall"] for r in part[a]], [r["recall"] for r in part[b]])
                for a, b in COMPARE}
        out[f"{name}-{lang}"] = {"methods": mean, "recall_difference": diff}
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--nea", type=Path, default=HERE / "../../neuro-evidence-agent")
    a = a.parse_args()
    db = store.connect(a.nea / "data/corpus/papers.db")
    sets = load_questions(a.nea)
    encode, rerank, info = models()
    start = time.perf_counter()
    search = Search(db, encode, rerank)
    info |= {"corpus": store.fingerprint(db), "index_seconds": round(time.perf_counter() - start, 1)}
    search.rerank("warm up")  # 첫 호출의 준비 시간을 질문 시간에서 뺀다.
    rows = evaluate(search, sets)
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "rows.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    result = json.dumps({"info": info, **summarize(rows)}, ensure_ascii=False, indent=1)
    (out / "result.json").write_text(result + "\n", "utf-8")
    print(result)


if __name__ == "__main__":
    main()
