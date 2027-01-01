"""미리 해 둔 예측을 돌려주는 서버.  OPS_HOME=<폴더> uvicorn serve:app"""
import datetime as dt

import pandas as pd
from fastapi import FastAPI, HTTPException

from daily import home

app = FastAPI(title="따릉이 수요 예측")


@app.get("/forecast/{station}")
def forecast(station: int, date: dt.date):
    path = home() / "forecasts" / f"{date}.parquet"
    if not path.exists():
        raise HTTPException(404, "이 날짜의 예측이 없습니다")
    t = pd.read_parquet(path)
    t = t[t["station"] == station].sort_values("hour")
    if t.empty:
        raise HTTPException(404, "이 대여소의 예측이 없습니다")
    return {"station": station, "date": date, "model_version": int(t["model_version"].iloc[0]),
            "rentals_by_hour": t["predicted"].round(2).tolist()}


@app.get("/health")
def health():
    """가장 최근에 예측해 둔 날짜. 오래된 날짜면 매일 작업이 멈춘 것이다."""
    return {"latest_forecast": max((f.stem for f in (home() / "forecasts").glob("*.parquet")), default=None)}
