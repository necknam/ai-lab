"""도구 설명 방식 비교. 같은 요청을 name, short, goal, full 네 방식으로 보낸다.

goal은 도구 설명은 short와 같고, 지시문에 전체 목적, 원하는 결과, 검수를 더한다.

  python run.py --env <키가 든 .env> --limit 2   # 문제 2개(방식별 1회)만
  python run.py --env <키가 든 .env>             # 전체. 멈춰도 이어서 실행된다
  python run.py --summary                        # 결과만 다시 계산
"""
import argparse
import asyncio
import json
import os
import random
import re
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from tasks import TASKS

HERE = Path(__file__).parent
OUT = HERE / "results"
MODEL, EFFORT, MAX_OUTPUT = "gpt-6-luna", "low", 1000
PRICE = {"in": 0.10, "out": 0.50}  # 100만 토큰당 달러. 캐시 할인은 계산하지 않는다.
MAX_USD = 0.20
REPEATS = 2
SYSTEM = """오늘은 2026-12-29 화요일입니다. 당신은 개인 비서입니다.
요청을 도구 하나로 바로 처리할 수 있으면 그 도구를 한 번만 부르세요. 되묻지 않습니다. 받는 사람은 이름만으로 지정할 수 있습니다.
처리할 수 있는 도구가 없으면 도구를 부르지 말고 짧게 답하세요."""
GOAL = """
전체 목적: 사용자가 다시 고치거나 확인할 필요 없이, 부탁한 일이 한 번에 뜻대로 끝나게 하는 것입니다.
원하는 결과: 사용자가 실제로 바라는 일 하나만 정확히 처리되고, 말한 날짜, 시각, 사람, 내용이 빠지거나 달라지지 않습니다. 부탁하지 않은 일은 일어나지 않습니다.
검수: 도구를 부르기 전에 고른 도구가 이 결과를 만드는지, 비슷한 다른 도구가 더 맞지는 않는지, 넣은 값이 요청과 같은지 스스로 확인하고 틀리면 고치세요."""
# 방식: (도구 설명, 지시문)
STYLES = {"name": ("name", SYSTEM), "short": ("short", SYSTEM), "goal": ("short", SYSTEM + GOAL),
          "full": ("full", SYSTEM)}


async def fetch_tools(style):
    """MCP 서버를 띄워 도구 목록을 받는다."""
    env = {"PYTHONPATH": os.environ.get("PYTHONPATH", "")}
    server = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py"), "--style", style], env=env)
    async with Client(server) as client:
        return (await client.list_tools()).tools


def function_tool(tool):
    """MCP 도구를 Responses API의 function tool로 바꾼다."""
    out = {"type": "function", "name": tool.name, "parameters": tool.input_schema, "strict": False}
    if tool.description:
        out["description"] = tool.description
    return out


def same(key, want, got):
    """인자 하나를 채점한다."""
    if isinstance(got, list):
        got = " ".join(map(str, got))
    if not isinstance(got, str):
        return False
    if key.endswith("time"):
        m = re.fullmatch(r"(\d{1,2}):(\d{2})(:00)?", got.strip())
        return bool(m) and f"{int(m[1]):02d}:{m[2]}" == want
    if key.endswith("date"):
        return got.strip() == want
    return want.replace(" ", "").lower() in got.replace(" ", "").lower()


def grade(task, calls, status="completed"):
    """(도구가 맞음, 도구와 인자가 모두 맞음, 고른 도구)를 돌려준다. calls는 [(이름, 인자 JSON 문자열)]."""
    chosen = "none" if not calls else calls[0][0] if len(calls) == 1 else "multiple"
    tool_ok = status == "completed" and chosen == (task["tool"] or "none")
    ok = tool_ok
    if ok and calls:
        try:
            args = json.loads(calls[0][1])
            ok = all(same(k, v, args.get(k)) for k, v in task["args"].items())
        except (ValueError, AttributeError):
            ok = False
    return tool_ok, ok, chosen


def read(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []


def append(path, row):
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


class Model:
    def __init__(self, client, log):
        self.client, self.log = client, log
        self.spent = sum(r["usd"] for r in read(log))

    def ask(self, key, task, system, tools):
        # 입력 토큰은 UTF-8 바이트 수보다 많지 않다고 보고 최악의 비용을 잡는다.
        size = len((system + task["request"] + json.dumps(tools, ensure_ascii=False)).encode())
        worst = (size * PRICE["in"] + MAX_OUTPUT * PRICE["out"]) / 1e6
        if self.spent + worst > MAX_USD:
            raise SystemExit(f"누적 ${self.spent:.4f}: 한도 ${MAX_USD:.2f}를 넘을 수 있어 멈춥니다")
        r = self.client.responses.create(model=MODEL, instructions=system, input=task["request"], tools=tools,
                                         tool_choice="auto", store=False, max_output_tokens=MAX_OUTPUT,
                                         reasoning={"effort": EFFORT})
        usd = (r.usage.input_tokens * PRICE["in"] + r.usage.output_tokens * PRICE["out"]) / 1e6
        self.spent += usd
        row = {"key": key, "model": r.model, "status": r.status, "tokens_in": r.usage.input_tokens,
               "tokens_out": r.usage.output_tokens, "usd": usd,
               "calls": [[o.name, o.arguments] for o in r.output if o.type == "function_call"],
               "output": r.output_text}
        append(self.log, row)
        return row


def interval(values, seed=0, n=10000):
    """문제를 다시 뽑아 구한 평균의 95% 구간."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(n))
    return [round(means[int(n * q)], 3) for q in (0.025, 0.975)]


def summarize(rows):
    tasks = {task["id"]: task for task in TASKS}
    graded = []
    for r in rows:
        style, task_id, _ = r["key"].split("/")
        tool_ok, ok, chosen = grade(tasks[task_id], r["calls"], r["status"])
        graded.append({**r, "style": style, "task": tasks[task_id], "tool_ok": tool_ok, "ok": ok, "chosen": chosen})

    def rate(group, field):
        return round(sum(g[field] for g in group) / len(group), 3) if group else None

    out = {"calls": len(rows), "styles": {}, "differences": {}, "confusions": {}}
    for style in STYLES:
        group = [g for g in graded if g["style"] == style]
        if not group:
            continue
        out["styles"][style] = {
            "calls": len(group), "tool_and_args": rate(group, "ok"), "tool": rate(group, "tool_ok"),
            "tool_and_args_hard": rate([g for g in group if g["task"]["hard"]], "ok"),
            "no_call_when_none": rate([g for g in group if not g["task"]["tool"]], "tool_ok"),
            "multiple": sum(g["chosen"] == "multiple" for g in group),
            "incomplete": sum(g["status"] != "completed" for g in group),
            "tokens_in": sum(g["tokens_in"] for g in group),
            "tokens_in_per_call": round(sum(g["tokens_in"] for g in group) / len(group)),
            "usd": round(sum(g["usd"] for g in group), 4)}
        wrong = {}
        for g in group:
            expected = g["task"]["tool"] or "none"
            if g["chosen"] != expected:
                pair = f"{expected} -> {g['chosen']}"
                wrong[pair] = wrong.get(pair, 0) + 1
        out["confusions"][style] = dict(sorted(wrong.items(), key=lambda x: (-x[1], x[0])))
    by = {}
    for g in graded:
        by.setdefault((g["style"], g["task"]["id"]), []).append(g)
    for a, b in (("full", "short"), ("goal", "short"), ("goal", "full"), ("short", "name"), ("full", "name")):
        ids = [i for i in tasks if (a, i) in by and (b, i) in by]
        if not ids:
            continue
        out["differences"][f"{a}-{b}"] = {"tasks": len(ids)}
        for field, label in (("ok", "tool_and_args"), ("tool_ok", "tool")):
            values = [rate(by[a, i], field) - rate(by[b, i], field) for i in ids]
            out["differences"][f"{a}-{b}"][label] = {"mean": round(sum(values) / len(values), 3),
                                                     "ci95": interval(values)}
    return out


def table(confusions):
    """어떤 도구를 무엇으로 골랐는지 방식별 횟수 표."""
    pairs = sorted({p for c in confusions.values() for p in c},
                   key=lambda p: (-sum(c.get(p, 0) for c in confusions.values()), p))
    lines = ["| 정답 -> 고른 것 | " + " | ".join(STYLES) + " |", "| --- |" + " --- |" * len(STYLES)]
    lines += [f"| {p} | " + " | ".join(str(confusions.get(s, {}).get(p, 0)) for s in STYLES) + " |" for p in pairs]
    return "\n".join(lines) + "\n"


def jobs():
    """(문제, 몇 번째, 방식 순서). 한 번씩 모두 돈 뒤에 두 번째를 돌고, 순서는 섞는다."""
    rng, out = random.Random(0), []
    for repeat in range(REPEATS):
        order = list(TASKS)
        rng.shuffle(order)
        out += [(task, repeat, rng.sample(list(STYLES), len(STYLES))) for task in order]
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--env")
    p.add_argument("--limit", type=int)
    p.add_argument("--summary", action="store_true")
    args = p.parse_args()
    log = OUT / "calls.jsonl"
    if not args.summary:
        from dotenv import load_dotenv
        from openai import OpenAI
        load_dotenv(args.env)
        model = Model(OpenAI(), log)
        tools = {s: [function_tool(t) for t in asyncio.run(fetch_tools(described))] for s, (described, _) in STYLES.items()}
        done = {r["key"] for r in read(log)}
        for task, repeat, styles in jobs()[:args.limit]:
            for style in styles:
                key = f"{style}/{task['id']}/{repeat}"
                if key in done:
                    continue
                row = model.ask(key, task, STYLES[style][1], tools[style])
                print(key, grade(task, row["calls"], row["status"])[1:], f"${model.spent:.4f}", flush=True)
    result = summarize(read(log))
    OUT.mkdir(exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")
    (OUT / "confusions.md").write_text(table(result["confusions"]), "utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(table(result["confusions"]))


if __name__ == "__main__":
    main()
