"""버그 고치기 비교. 첫 시도는 함께 쓰고, 실패하면 두 방법으로 각각 두 번 더 시도한다.

  python run.py --env <키가 든 .env> --limit 2   # 문제 2개만
  python run.py --env <키가 든 .env>             # 전체. 멈춰도 이어서 실행된다
  python run.py --summary                        # 결과만 다시 계산
"""
import argparse
import json
import random
import re
from pathlib import Path

from bugs import cases, plant
from check import hidden, visible

HERE = Path(__file__).parent
OUT = HERE / "results"
MODEL, EFFORT, MAX_OUTPUT = "gpt-6-luna", "low", 8000
PRICE = {"in": 0.10, "out": 0.50}  # 100만 토큰당 달러(2026-12-29 확인). 캐시 할인은 계산하지 않는다.
MAX_USD = 0.80
REPEATS, RETRIES = 2, 2

SYSTEM = """You fix bugs in a Python module. The docstrings and comments (in Korean) describe the correct behavior.
Return the whole corrected module in one ```python code block. Keep every function name and signature.
Do not add imports. Change only what is needed to fix the bugs."""
FIRST = "This module has one or more bugs. Fix all of them.\n\n```python\n{code}```"
RETRY = "This module still has one or more bugs: the test suite fails. Fix all of them.\n\n```python\n{code}```"
READ = "\n\nTest output:\n```\n{output}\n```"


def code_in(text):
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", text, re.S)
    return blocks[-1] if blocks else ""


class Model:
    def __init__(self, client, log):
        self.client, self.log = client, log
        self.spent = sum(r["usd"] for r in read(log))

    def ask(self, key, prompt):
        worst = ((len(SYSTEM) + len(prompt)) * PRICE["in"] + MAX_OUTPUT * PRICE["out"]) / 1e6
        if self.spent + worst > MAX_USD:
            raise SystemExit(f"누적 ${self.spent:.4f}: 한도 ${MAX_USD:.2f}를 넘을 수 있어 멈춥니다")
        r = self.client.responses.create(model=MODEL, instructions=SYSTEM, input=prompt, store=False,
                                         max_output_tokens=MAX_OUTPUT, reasoning={"effort": EFFORT})
        usd = (r.usage.input_tokens * PRICE["in"] + r.usage.output_tokens * PRICE["out"]) / 1e6
        self.spent += usd
        append(self.log, {"key": key, "model": r.model, "status": r.status, "tokens_in": r.usage.input_tokens,
                          "tokens_out": r.usage.output_tokens, "usd": usd, "prompt": prompt, "output": r.output_text})
        return r.output_text, usd


def read(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []


def append(path, row):
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def attempt(model, key, module, prompt, before):
    text, usd = model.ask(key, prompt)
    code = code_in(text) or before  # 코드가 없으면 고치지 않은 것으로 본다
    passed, failed, output = visible(module, code)
    return {"usd": usd, "code": code, "passed": passed, "failed": failed, "output": output,
            "hidden": passed and hidden(module, code)}


def solve(model, case, repeat):
    module, key = case["module"], f"{case['id']}/{repeat}"
    start = plant(module, case["bugs"])
    first = attempt(model, f"{key}/first", module, FIRST.format(code=start), start)
    arms = {}
    for arm in ("blind", "read"):
        steps = [first]
        while not steps[-1]["passed"] and len(steps) <= RETRIES:
            last = steps[-1]
            prompt = RETRY.format(code=last["code"])
            if arm == "read":
                prompt += READ.format(output=last["output"])
            steps.append(attempt(model, f"{key}/{arm}{len(steps)}", module, prompt, last["code"]))
        arms[arm] = steps[1:]
    return {"key": key, "case": case["id"], "bugs": case["bugs"], "first": first, **arms}


def interval(by_case, seed=0, n=10000):
    """문제를 다시 뽑아 구한 평균의 95% 구간."""
    rng, values = random.Random(seed), list(by_case.values())
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(n))
    return [round(means[int(n * q)], 3) for q in (0.025, 0.975)]


def summarize(rows):
    final = {"once": lambda r: r["first"], "blind": lambda r: (r["blind"] or [r["first"]])[-1],
             "read": lambda r: (r["read"] or [r["first"]])[-1]}
    out = {"runs": len(rows), "first_failed": sum(not r["first"]["passed"] for r in rows), "methods": {}}
    for name, last in final.items():
        extra = [s for r in rows for s in r.get(name, [])]
        steps = [([r["first"]] + r.get(name, [])) for r in rows]
        pairs = [(a, b) for s in steps for a, b in zip(s, s[1:])]
        fixed = sum(last(r)["hidden"] for r in rows)
        usd = sum(r["first"]["usd"] for r in rows) + sum(s["usd"] for s in extra)
        out["methods"][name] = {
            "fixed": fixed, "rate": round(fixed / len(rows), 3),
            "passed_visible_only": sum(last(r)["passed"] and not last(r)["hidden"] for r in rows),
            "retries": len(pairs), "same_failures_after_retry": sum(a["failed"] == b["failed"] for a, b in pairs),
            "usd": round(usd, 4), "usd_per_fixed": round(usd / fixed, 5) if fixed else None}
    out["differences"] = {}
    for a, b in (("read", "blind"), ("blind", "once"), ("read", "once")):
        by_case = {}
        for r in rows:
            by_case.setdefault(r["case"], []).append(final[a](r)["hidden"] - final[b](r)["hidden"])
        by_case = {c: sum(v) / len(v) for c, v in by_case.items()}
        out["differences"][f"{a}-{b}"] = {"mean": round(sum(by_case.values()) / len(by_case), 3),
                                          "ci95": interval(by_case)}
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--env")
    p.add_argument("--limit", type=int)
    p.add_argument("--summary", action="store_true")
    args = p.parse_args()
    path = OUT / "runs.jsonl"
    if not args.summary:
        from dotenv import load_dotenv
        from openai import OpenAI
        load_dotenv(args.env)
        model = Model(OpenAI(), OUT / "calls.jsonl")
        done = {r["key"] for r in read(path)}
        # 한 번씩 모두 돈 뒤에 두 번째를 돈다. 문제 종류가 고르게 섞이도록 순서를 섞는다.
        order = cases()
        random.Random(0).shuffle(order)
        todo = [(c, i) for i in range(REPEATS) for c in order][:args.limit]
        for case, i in todo:
            if f"{case['id']}/{i}" in done:
                continue
            row = solve(model, case, i)
            append(path, row)
            ends = [(row[a] or [row["first"]])[-1]["hidden"] for a in ("blind", "read")]
            print(row["key"], "첫 시도", row["first"]["hidden"], "그냥/읽고", *ends, f"${model.spent:.4f}", flush=True)
    result = summarize(read(path))
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
