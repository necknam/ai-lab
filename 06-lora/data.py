"""KLUE-YNAT(뉴스 제목 주제 분류)을 받아 학습용과 시험용으로 고른다. 지시문도 여기 있다."""
import functools
import json
import random
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/KLUE-benchmark/KLUE/main/klue_benchmark/ynat-v1.1/ynat-v1.1_{}.json"
CACHE = Path(__file__).parent / "cache"
LABELS = ["정치", "경제", "사회", "생활문화", "세계", "IT과학", "스포츠"]
SYSTEM = """뉴스 제목의 주제를 하나 고르세요. 번호 하나만 답하세요.
1 정치: 국회, 정당, 선거, 청와대, 외교, 국방, 북한
2 경제: 금융, 증권, 산업, 기업 실적, 부동산, 물가
3 사회: 사건, 재판, 교육, 노동, 환경, 지역 소식
4 생활문화: 건강, 여행, 공연, 책, 종교, 날씨
5 세계: 다른 나라에서 일어난 일
6 IT과학: 인터넷, 통신, 컴퓨터, 게임, 과학
7 스포츠: 경기, 선수, 구단"""
TEST_SIZE, TEST_SEED, FEW_SEED = 1000, 20270101, 7
SIZES = (70, 700, 7000)
SEEDS = (0, 1, 2)


@functools.cache
def load(split):
    CACHE.mkdir(exist_ok=True)
    path = CACHE / f"{split}.json"
    if not path.exists():
        urllib.request.urlretrieve(URL.format(split), path)
    rows = json.loads(path.read_text("utf-8"))
    return [(r["guid"], r["title"], LABELS.index(r["label"])) for r in rows]


def balanced(rows, size, seed):
    """주제마다 같은 수를 뽑아 섞는다."""
    rng = random.Random(seed)
    out = []
    for label in range(len(LABELS)):
        out += rng.sample([r for r in rows if r[2] == label], size // len(LABELS))
    rng.shuffle(out)
    return out


def exam_rows():
    """시험용 1,000개. 원래 비율 그대로 무작위로 뽑는다."""
    return random.Random(TEST_SEED).sample(load("dev"), TEST_SIZE)


@functools.cache
def few_shot():
    """큰 모델에 보여 줄 예시 14개(주제마다 2개)."""
    return balanced(load("train"), 14, FEW_SEED)
