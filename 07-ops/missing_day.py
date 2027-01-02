"""어제 자료를 버렸을 때 오늘 예측이 얼마나 나빠지는지. 비워 둔 것과 지난주로 채운 것을 비교한다.

Airflow로 돌려 보다 문제를 찾은 뒤에 추가한 비교다. 시험 기간에서 엿새마다 하루씩 본다.
"""
import json

import pandas as pd

from pipeline import END, TEST, fill, predict, score, table, train
from simulate import RESULTS, read, rmse

from features import build, usable  # pipeline이 02-bike 폴더를 알려 준 뒤에 가져온다

rows, weather = read()
y, f, days, _ = table(rows, weather, END)
ok, first = usable(y, f), days.get_loc(pd.Timestamp(TEST))
model, log = train(y, f, first), []
for d in range(first + 1, len(days), 6):
    a = d - 378  # 작년 값까지만 있으면 된다
    part, span = y[:, a:d + 1].copy(), days[a:d + 1]
    part[:, -2] = float("nan")
    versions = {"자료가 모두 있음": (f, d), "어제를 비워 둠": (build(part, span, weather), len(span) - 1),
                "어제를 지난주로 채움": (build(fill(part), span, weather), len(span) - 1)}
    log += [{"way": name, **score(y[:, d], predict(model, g, i), ok[:, d])} for name, (g, i) in versions.items()]
t = pd.DataFrame(log)
out = {name: {"days": len(g), "rmse": round(rmse(g), 4), "bias": round(g["predicted"].sum() / g["actual"].sum() - 1, 4)}
       for name, g in t.groupby("way", sort=False)}
(RESULTS / "missing_day.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
print(out)
