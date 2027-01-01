"""매일 밤: 자료 검사 → 채점 → 판단 → (필요할 때만) 다시 학습 → 내일 예측.

자료 검사에서 걸리면 채점과 학습을 건너뛰고, 쓰던 모델로 내일 예측만 한다.
"""
import os
import sys
from pathlib import Path

import pendulum
from airflow.sdk import dag, get_current_context, task

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def today():
    return get_current_context()["logical_date"].in_timezone("Asia/Seoul").strftime("%Y-%m-%d")


# 과거를 되감을 때만 BIKE_REPLAY="첫날,마지막 날"을 준다. 밀린 날짜를 순서대로 하나씩 돌린다.
REPLAY = [pendulum.parse(d, tz="Asia/Seoul") for d in os.environ.get("BIKE_REPLAY", "").split(",") if d]
FIRST, LAST = REPLAY or (pendulum.datetime(2026, 1, 1, tz="Asia/Seoul"), None)


@dag(schedule="0 0 * * *", start_date=FIRST, end_date=LAST, catchup=bool(REPLAY), max_active_runs=1)
def bike_daily():
    @task.branch
    def check():
        import daily
        return "score" if daily.check(today()) else "forecast"

    @task
    def score():
        import daily
        daily.score(today())

    @task.branch
    def decide():
        import daily
        return "retrain" if daily.need_retrain(today()) else "forecast"

    @task
    def retrain():
        import daily
        daily.retrain(today())

    # 앞 작업이 건너뛰어졌어도 예측은 한다. 하나라도 실패하면 하지 않는다.
    @task(trigger_rule="none_failed")
    def forecast():
        import daily
        daily.forecast(today())

    first, decision, last = check(), decide(), forecast()
    first >> score() >> decision >> retrain() >> last
    first >> last
    decision >> last


bike_daily()
