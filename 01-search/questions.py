"""무작위 문단에서 새 질문을 만든다. 검색을 거치지 않아 어느 방법에도 유리하지 않게 뽑는다."""
import argparse
import json
import random
import tempfile
from pathlib import Path

from neuro_evidence.corpus import store
from neuro_evidence.evaluation.judge import ask

HERE = Path(__file__).parent
PER_DISEASE, MIN_WORDS, SEED = 25, 60, 20261229
SYSTEM = """You write search questions for a test of paper search engines.
You get one passage from a neuroscience paper. Write one question that a curious reader could ask without having seen the paper, and that this passage answers with a specific finding or fact.
- Name the disease, drug, gene or animal needed to understand the question on its own. Never write "this study" or "the authors".
- Use your own words. Do not copy phrases of the passage, except names that have no other word.
- Write the same question in natural Korean. In Korean, keep only names such as genes or drugs in English letters when Korean readers do so.
- If the passage has no specific finding or fact (for example: author notes, statistics methods, an outline), skip it.
Reply with one JSON object and nothing else:
{"skip": <true|false>, "question": "<English question or empty>", "question_ko": "<Korean question or empty>"}"""


def order(db, disease, seed=SEED):
    """질환 안에서 논문을 고르게: 논문을 섞고 논문마다 문단 하나씩 뽑는다."""
    rng, papers = random.Random(f"{seed}-{disease}"), {}
    for r in db.execute("SELECT p.pmcid, p.position, a.title, p.text FROM passages p JOIN papers a USING(pmcid) "
                        "WHERE a.disease=? ORDER BY p.id", (disease,)):
        if len(r["text"].split()) >= MIN_WORDS:
            papers.setdefault(r["pmcid"], []).append(dict(r))
    picked = [rng.choice(papers[p]) for p in sorted(papers)]
    rng.shuffle(picked)
    return picked


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--nea", type=Path, default=HERE / "../../neuro-evidence-agent")
    a.add_argument("--model", default="claude-sonnet-5-6")
    a = a.parse_args()
    db, out = store.connect(a.nea / "data/corpus/papers.db"), HERE / "data/new_questions.jsonl"
    out.parent.mkdir(exist_ok=True)
    rows = [json.loads(x) for x in out.read_text("utf-8").splitlines()] if out.exists() else []
    done = {(r["pmcid"], r["position"]) for r in rows}
    with tempfile.TemporaryDirectory() as tmp:
        system = Path(tmp) / "system.md"
        system.write_text(SYSTEM, "utf-8")
        for disease in [r[0] for r in db.execute("SELECT DISTINCT disease FROM papers ORDER BY disease")]:
            n = sum(r["disease"] == disease and not r["skip"] for r in rows)
            for p in order(db, disease):
                if n == PER_DISEASE:
                    break
                if (p["pmcid"], p["position"]) in done:
                    continue
                r, models = ask(system, f"Paper: {p['title']}\n\nPassage:\n{p['text']}", a.model, tmp)
                if type(r.get("skip")) is not bool or not (r["skip"] or (r.get("question") and r.get("question_ko"))):
                    raise ValueError(f"형식이 다릅니다: {r}")
                row = {"question_id": f"new-{len(rows) + 1:03d}", "disease": disease, "pmcid": p["pmcid"],
                       "position": p["position"], "skip": r["skip"], "question": r.get("question", ""),
                       "question_ko": r.get("question_ko", ""), "models": models}
                rows.append(row)
                with out.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += not r["skip"]
                print(disease, n, "/", PER_DISEASE, flush=True)
            if n < PER_DISEASE:
                raise SystemExit(f"{disease}: 질문이 {n}개뿐입니다.")


if __name__ == "__main__":
    main()
