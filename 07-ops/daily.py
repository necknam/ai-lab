"""하루 작업을 파일로 이어 붙인 것. Airflow의 각 작업이 이 함수를 하나씩 부른다.

inbox/날짜.parquet      그날 들어온 자료
accepted/날짜.parquet   검사를 통과한 자료 (history.parquet는 운영을 시작하기 전의 자료)
forecasts/날짜.parquet  그날을 전날 밤에 예측한 것
scores/날짜.json        그날의 채점
alerts.jsonl            사람에게 알릴 일
모델과 학습 기록은 MLflow에 두고, 지금 쓰는 모델에 champion 이름표를 붙인다.
"""
import json
import os
import shutil
import tempfile
from pathlib import Path

import lightgbm as lgb
import mlflow
import numpy as np
import pandas as pd

import pipeline as p
from features import usable

NAME, ALIAS = "bike-demand", "champion"


def home():
    return Path(os.environ["OPS_HOME"])


def client():
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{home()}/mlflow.db"))
    return mlflow.MlflowClient()


def iso(day):
    return f"{pd.Timestamp(day):%Y-%m-%d}"


def alert(day, kind, text):
    """연습이라 파일에만 남긴다. 실제로는 여기서 메신저나 메일로 보낸다. 다시 실행해도 한 번만 남긴다."""
    path, row = home() / "alerts.jsonl", {"date": iso(day), "kind": kind, "text": text}
    old = path.read_text("utf-8").splitlines() if path.exists() else []
    line = json.dumps(row, ensure_ascii=False)
    if line not in old:
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def setup(rows, weather, start):
    """start 전날까지를 지난 자료로 두고, 첫 모델과 첫 예측을 만든다."""
    for name in ("inbox", "accepted", "forecasts", "scores"):
        (home() / name).mkdir(parents=True, exist_ok=True)
    client()
    if mlflow.get_experiment_by_name(NAME) is None:
        mlflow.create_experiment(NAME, artifact_location=(home() / "models").as_uri())
    rows[rows["date"] < start].to_parquet(home() / "history.parquet", index=False)
    weather.to_csv(home() / "weather.csv", index=False)
    before = pd.Timestamp(start) - pd.Timedelta(days=1)
    retrain(before)
    forecast(before)


def accepted():
    return pd.concat([pd.read_parquet(home() / "history.parquet")]
                     + [pd.read_parquet(f) for f in sorted((home() / "accepted").glob("*.parquet"))])


def features(last):
    weather = pd.read_csv(home() / "weather.csv", parse_dates=["time"])
    return p.table(accepted(), weather, last)


def check(day):
    """통과하면 accepted로 옮겨 적고 참. 이상하면 알리고 거짓. 이상한 자료는 학습에도 예측에도 쓰지 않는다."""
    path = home() / "inbox" / f"{iso(day)}.parquet"
    rows = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["station", "date", "hour", "count"])
    past = accepted()
    first = pd.Timestamp(day) - pd.Timedelta(days=28)
    past = past[(past["date"] >= first) & (past["date"] < pd.Timestamp(day))]
    problems = p.check(rows, [p.profile(r) for _, r in past.groupby("date")])
    if problems:
        alert(day, "자료 이상", ", ".join(problems))
        return False
    shutil.copy(path, home() / "accepted" / path.name)
    return True


def score(day):
    """어제 밤에 해 둔 오늘 예측을 실제와 견준다."""
    y, f, days, stations = features(day)
    d = days.get_loc(pd.Timestamp(day))
    guess = pd.read_parquet(home() / "forecasts" / f"{iso(day)}.parquet")
    guess = guess.set_index(["station", "hour"])["predicted"].unstack().reindex(stations).to_numpy()
    s = p.score(y[:, d], guess, usable(y, f)[:, d])
    (home() / "scores" / f"{iso(day)}.json").write_text(json.dumps(s), "utf-8")
    return s


def champion():
    return client().get_model_version_by_alias(NAME, ALIAS)


def need_retrain(day):
    """지난 채점만 보고 판단한다. 학습한 다음 날부터의 날짜를 센다."""
    files = [f for f in sorted((home() / "scores").glob("*.json")) if f.stem <= iso(day)]
    scores = [json.loads(f.read_text("utf-8")) for f in files]
    trained = pd.Timestamp(champion().tags["trained_through"])
    again = p.should_retrain(scores, (pd.Timestamp(day) - trained).days)
    if again:
        alert(day, "다시 학습", f"최근 {p.WINDOW}일 예측 합계가 실제보다 {p.bias(scores[-p.WINDOW:]):+.1%}")
    return again


def retrain(day):
    """day까지의 자료로 학습해 MLflow에 올리고 champion으로 바꾼다."""
    y, f, days, stations = features(day)
    model = p.train(y, f, len(days))
    c = client()
    mlflow.set_experiment(NAME)
    with mlflow.start_run(run_name=iso(day)) as run, tempfile.TemporaryDirectory() as tmp:
        mlflow.log_params({"trained_through": iso(day), "rounds": p.ROUNDS, **p.PARAMS})
        mlflow.log_metrics({"rows": model["rows"], "train_seconds": model["seconds"]})
        model["booster"].save_model(Path(tmp) / "model.txt")
        np.savez(Path(tmp) / "base.npz", base=model["base"], stations=stations)
        mlflow.log_artifacts(tmp, "model")
        source = mlflow.get_artifact_uri("model")
    if not c.search_registered_models(f"name='{NAME}'"):
        c.create_registered_model(NAME)
    version = c.create_model_version(NAME, source, run.info.run_id, tags={"trained_through": iso(day)})
    c.set_registered_model_alias(NAME, ALIAS, version.version)
    return version.version


def load_champion():
    version = champion()
    path = Path(mlflow.artifacts.download_artifacts(version.source))
    extra = np.load(path / "base.npz")
    return {"booster": lgb.Booster(model_file=path / "model.txt"), "base": extra["base"]}, extra["stations"], version


def forecast(day):
    """다음 날 24시간을 예측해 둔다."""
    target = pd.Timestamp(day) + pd.Timedelta(days=1)
    _, f, days, stations = features(target)
    model, known, version = load_champion()
    assert np.array_equal(known, stations)
    out = p.predict(model, f, len(days) - 1)
    pd.DataFrame({"station": np.repeat(stations, 24), "hour": np.tile(np.arange(24), len(stations)),
                  "predicted": out.ravel(), "model_version": version.version}
                 ).to_parquet(home() / "forecasts" / f"{iso(target)}.parquet", index=False)
