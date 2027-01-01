"""큰 모델(OpenAI API): 지시문만 쓴 것과 예시 14개를 더한 것.

  python api.py --env <키가 든 .env> --limit 5   # 방법마다 5개만. 결과는 이어서 쓴다
  python api.py --env <키가 든 .env>             # 전체. 멈춰도 이어서 실행된다
"""
import argparse
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from data import LABELS, SYSTEM, few_shot, exam_rows
from score import RESULTS, append, read

MODEL, EFFORT, MAX_OUTPUT = "gpt-6-luna", "low", 500
PRICE = {"in": 0.10, "out": 0.50}  # 100만 토큰당 달러. 캐시 할인은 계산하지 않는다.
MAX_USD = 0.30
WORKERS = 8


def system(method):
    if method == "big_prompt":
        return SYSTEM
    return SYSTEM + "\n\n예시:\n" + "\n".join(f"{title} → {label + 1}" for _, title, label in few_shot())


class Budget:
    """보내기 전에 최악의 비용을 잡아 두어, 동시에 보내도 한도를 넘지 않게 한다."""

    def __init__(self, spent):
        self.spent, self.held, self.lock = spent, 0.0, threading.Lock()

    def hold(self, usd):
        with self.lock:
            if self.spent + self.held + usd > MAX_USD:
                raise RuntimeError(f"누적 ${self.spent:.4f}: 한도 ${MAX_USD:.2f}를 넘을 수 있어 멈춥니다")
            self.held += usd

    def settle(self, held, usd):
        with self.lock:
            self.held -= held
            self.spent += usd


def ask(client, budget, method, guid, title):
    text = system(method)
    # 입력 토큰은 UTF-8 바이트 수보다 많지 않다고 본다. 오류가 나면 잡아 둔 비용을 쓴 것으로 둔다.
    worst = (len((text + title).encode()) * PRICE["in"] + MAX_OUTPUT * PRICE["out"]) / 1e6
    budget.hold(worst)
    start = time.time()
    r = client.responses.create(model=MODEL, instructions=text, input=title, store=False,
                                max_output_tokens=MAX_OUTPUT, reasoning={"effort": EFFORT})
    usd = (r.usage.input_tokens * PRICE["in"] + r.usage.output_tokens * PRICE["out"]) / 1e6
    budget.settle(worst, usd)
    answer = r.output_text.strip()
    valid = answer in {str(i + 1) for i in range(len(LABELS))}
    return {"method": method, "guid": guid, "pred": int(answer) - 1 if valid else -1, "output": answer,
            "status": r.status, "model": r.model, "tokens_in": r.usage.input_tokens,
            "tokens_out": r.usage.output_tokens, "usd": usd, "ms": round((time.time() - start) * 1000)}


def main():
    from dotenv import dotenv_values
    from openai import OpenAI
    a = argparse.ArgumentParser()
    a.add_argument("--env", required=True)
    a.add_argument("--limit", type=int)
    a = a.parse_args()
    client = OpenAI(api_key=dotenv_values(a.env)["OPENAI_API_KEY"], max_retries=0, timeout=60)
    path = RESULTS / "api.jsonl"
    old = read(path)
    budget = Budget(sum(r["usd"] for r in old))
    have = {(r["method"], r["guid"]) for r in old}
    jobs = [(m, g, t) for g, t, _ in exam_rows()[:a.limit] for m in ("big_prompt", "big_few") if (m, g) not in have]
    failed = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = [pool.submit(ask, client, budget, *job) for job in jobs]
        for f in futures:
            try:
                append(path, f.result())
            except Exception as e:  # 실패한 요청은 저장하지 않으므로 다시 실행하면 이어서 보낸다
                failed += 1
                if failed <= 3:
                    print(type(e).__name__, e, flush=True)
    print(f"끝 {len(jobs) - failed}건, 실패 {failed}건, 누적 ${budget.spent:.4f}")


if __name__ == "__main__":
    main()
