"""PC의 작은 모델: 지시문만 쓴 것, LoRA로 학습한 것, 학습한 뒤 4비트로 줄인 것.

  python local.py --limit 20   # 작게 확인(결과를 저장하지 않음)
  python local.py              # 전체. 멈춰도 끝난 방법은 건너뛴다
"""
import argparse
import gc
import math
import time

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from data import CACHE, LABELS, SEEDS, SIZES, SYSTEM, balanced, load, exam_rows
from score import RESULTS, append, done

MODEL = "Qwen/Qwen3-0.6B"
LORA = {"r": 16, "lora_alpha": 32, "lora_dropout": 0.05, "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"]}
LR, BATCH, EPOCHS, MIN_STEPS = 2e-4, 16, 3, 200
MICRO = 4  # 묶음 16개를 4개씩 나눠 계산해 더한다. 그래픽 메모리 8GB에 맞추려는 것이고 학습 설정은 같다
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DTYPE = torch.bfloat16


def tokenizer():
    tok = AutoTokenizer.from_pretrained(MODEL)
    tok.padding_side = "left"  # 마지막 자리가 늘 답을 쓸 자리가 된다
    return tok


def answer_ids(tok):
    ids = [tok.encode(str(i + 1), add_special_tokens=False) for i in range(len(LABELS))]
    assert all(len(i) == 1 for i in ids)
    return [i[0] for i in ids]


def encode(tok, titles):
    texts = [tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": t}],
                                     tokenize=False, add_generation_prompt=True, enable_thinking=False)
             for t in titles]
    return tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(DEVICE)


def logits(model, tok, titles, ids):
    """답 자리에서 1~7번의 점수. 글을 짓지 않고 일곱 번호만 견준다."""
    return model(**encode(tok, titles), logits_to_keep=1).logits[:, -1, ids].float()


def base(four_bit=False):
    if not four_bit:
        return AutoModelForCausalLM.from_pretrained(MODEL, dtype=DTYPE).to(DEVICE)
    config = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=DTYPE)
    return AutoModelForCausalLM.from_pretrained(MODEL, quantization_config=config, device_map={"": 0})


def train(rows, seed, tok, ids):
    torch.manual_seed(seed)
    model = get_peft_model(base(), LoraConfig(task_type="CAUSAL_LM", **LORA))
    params = [p for p in model.parameters() if p.requires_grad]
    for p in params:
        p.data = p.data.float()
    per_epoch = math.ceil(len(rows) / BATCH)
    epochs = max(EPOCHS, math.ceil(MIN_STEPS / per_epoch))
    steps = per_epoch * epochs
    optimizer = torch.optim.AdamW(params, lr=LR, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min((s + 1) / (0.1 * steps), (steps - s) / (0.9 * steps)))
    model.train()
    start, total = time.time(), 0.0
    for _ in range(epochs):
        order = torch.randperm(len(rows)).tolist()
        for i in range(0, len(rows), BATCH):
            batch = [rows[j] for j in order[i:i + BATCH]]
            for k in range(0, len(batch), MICRO):
                part = batch[k:k + MICRO]
                with torch.autocast(DEVICE, DTYPE):
                    out = logits(model, tok, [r[1] for r in part], ids)
                target = torch.tensor([r[2] for r in part], device=DEVICE)
                loss = torch.nn.functional.cross_entropy(out, target, reduction="sum") / len(batch)
                loss.backward()
                total += loss.item()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            optimizer.step()
            schedule.step()
            optimizer.zero_grad()
    return model, {"steps": steps, "epochs": epochs, "train_seconds": round(time.time() - start, 1),
                   "mean_loss": round(total / steps, 4)}


@torch.no_grad()
def predict(model, tok, rows, ids, batch=32):
    model.eval()
    out = []
    for i in range(0, len(rows), batch):
        with torch.autocast(DEVICE, DTYPE):
            out += logits(model, tok, [r[1] for r in rows[i:i + batch]], ids).argmax(-1).tolist()
    return out


def evaluate(name, seed, model, tok, rows, ids, extra, save=True):
    predict(model, tok, rows[:8], ids, 1)  # 첫 실행의 준비 시간을 빼려고 한 번 돌린다
    start = time.time()
    predict(model, tok, rows[:100], ids, 1)
    ms = (time.time() - start) / len(rows[:100]) * 1000
    row = {"method": name, "seed": seed, "pred": predict(model, tok, rows, ids), "ms_per_title": round(ms, 1),
           "weights_mb": round(model.get_memory_footprint() / 2**20), **extra}
    print(name, seed, {k: v for k, v in row.items() if k != "pred"},
          "맞힌 비율", sum(p == r[2] for p, r in zip(row["pred"], rows)) / len(rows) if not save else "(저장)", flush=True)
    if save:
        append(RESULTS / "local.jsonl", row)


def free(*models):
    del models
    gc.collect()
    torch.cuda.empty_cache()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--limit", type=int)
    a = a.parse_args()
    save = not a.limit
    tok, pool, rows = tokenizer(), load("train"), exam_rows()[:a.limit]
    ids = answer_ids(tok)
    finished = done(RESULTS / "local.jsonl") if save else set()
    if ("small_prompt", 0) not in finished:
        model = base()
        evaluate("small_prompt", 0, model, tok, rows, ids, {}, save)
        del model
        free()
    for size in SIZES if save else SIZES[:1]:
        for seed in SEEDS if save else SEEDS[:1]:
            name, last = f"lora_{size}", size == SIZES[-1] or not save
            adapter = CACHE / f"adapter_{size}_{seed}"
            if (name, seed) not in finished:
                model, info = train(balanced(pool, size, seed), seed, tok, ids)
                if last:
                    model.save_pretrained(adapter)
                evaluate(name, seed, model, tok, rows, ids, info, save)
                del model
                free()
            if last and (f"{name}_4bit", seed) not in finished and DEVICE == "cuda":
                model = PeftModel.from_pretrained(base(four_bit=True), adapter)
                evaluate(f"{name}_4bit", seed, model, tok, rows, ids, {}, save)
                del model
                free()


if __name__ == "__main__":
    main()
