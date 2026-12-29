# 01. 논문 검색 비교

**질문:** 논문 문단을 찾을 때 키워드, 의미, 결합, 재정렬 검색 중 무엇이 나은가? 한국어로 물으면 달라지는가?

상태: 실행 전. 아래 방법은 결과를 보기 전에 정했습니다(2026-12-29).

## 비교하는 방법

| 이름 | 내용 |
| --- | --- |
| keyword | SQLite FTS5(BM25). [neuro-evidence-agent](https://github.com/necknam/neuro-evidence-agent)에서 쓰던 검색 그대로 |
| vector | 질문과 문단을 BGE-M3로 숫자 벡터로 바꿔 가까운 순서로 |
| hybrid | keyword와 vector의 순위를 합침(RRF, k=60, 각각 100개) |
| rerank | hybrid 상위 50개를 BGE-reranker-v2-m3가 질문과 함께 읽고 다시 정렬 |

네 방법 모두 결과는 6개, 한 논문에서 최대 2개입니다. 에이전트가 쓰던 조건과 같습니다. 모델을 이 자료로 학습하거나 설정을 바꿔 가며 고르지 않습니다.

| 모델 | 라이선스 | 크기 |
| --- | --- | --- |
| [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) | MIT | 약 2.3GB |
| [BAAI/bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) | Apache 2.0 | 약 2.3GB |

실제로 쓴 모델의 커밋은 `results/result.json`에 남깁니다.

## 자료와 질문

- 뇌과학 논문 200편의 문단 8,553개
- **기존 질문 27개:** neuro-evidence-agent의 시험용 질문 중 답할 수 있는 것. 근거 문단 47개
- **새 질문 100개:** 질환마다 25개 문단을 무작위로 뽑고, Claude가 그 문단으로만 답할 수 있는 질문을 한국어와 영어로 만듦. 정답은 그 문단 하나

기존 질문의 근거는 AI가 키워드로 검색해 고른 것이라 키워드 검색에 유리할 수 있습니다. 그래서 검색을 거치지 않고 뽑은 새 질문을 따로 만들었고, 두 결과는 합치지 않습니다.

## 채점

- **주 지표 recall@6:** 결과 6개 안에 들어온 정답 문단의 비율(질문별 평균)
- 보조 지표: 정답 논문을 찾은 비율, MRR@6(정답이 몇 번째에 나왔는지), 질문당 시간
- 미리 정한 비교: 새 질문 100개의 recall@6에서 vector - keyword, hybrid - keyword, rerank - hybrid를 영어와 한국어로 각각 비교. 같은 질문끼리 짝지어 95% 구간을 내고, 0이 들어가면 차이가 있다고 말하지 않음

## 예상

결과를 보기 전에 적었습니다(2026-12-29).

> 당연히 둘 다 한 게 높겠지만, 비용 측면과 정확성 측면에 따라 쓰는 게 바뀔 거라 그 부분을 고려하지 않은 채로는 답할 수 없다.

"둘 다 한 것"은 합친 뒤 다시 정렬까지 하는 rerank로 이해했습니다.

그래서 정확성만으로 순위를 매기지 않고, 질문당 시간을 함께 놓고 고릅니다. 모델을 PC에서 무료로 돌리므로 여기서 비용은 시간과 GPU입니다.

## 실행

두 저장소를 나란히 두고, GPU가 있는 PC에서 실행합니다.

```bash
pip install -e ../neuro-evidence-agent && (cd ../neuro-evidence-agent && nea build)
pip install -r 01-search/requirements.txt
cd 01-search
python questions.py      # 새 질문 만들기(로그인된 claude 필요)
python run.py            # results/에 저장
pytest
```
