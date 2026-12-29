"""서버, 문제, 채점, 실행 흐름을 API 없이 시험한다."""
import asyncio
import collections
import copy
import json
import sys
import types

import pytest

import run
from server import STYLES, TOOLS
from tasks import TASKS


@pytest.fixture(scope="module")
def listed():
    return {s: asyncio.run(run.fetch_tools(s)) for s in STYLES}


def bare(schema):
    schema = copy.deepcopy(schema)
    for prop in schema["properties"].values():
        prop.pop("description", None)
    return schema


def test_styles_differ_only_in_descriptions(listed):
    names = [t.name for t in listed["name"]]
    assert len(names) == 14
    for style in STYLES:
        assert [t.name for t in listed[style]] == names
        assert [bare(t.input_schema) for t in listed[style]] == [bare(t.input_schema) for t in listed["name"]]
    assert all(t.description is None for t in listed["name"])
    assert all(t.description.count(".") == 1 for t in listed["short"])
    assert all(len(f.description) > 3 * len(s.description) for f, s in zip(listed["full"], listed["short"]))
    for style in STYLES:
        for tool in listed[style]:
            has = ["description" in p for p in tool.input_schema["properties"].values()]
            assert all(has) if style == "full" else not any(has)


def test_tasks_fit_the_schemas(listed):
    schemas = {t.name: t.input_schema for t in listed["name"]}
    assert len(TASKS) == 70 and len({t["request"] for t in TASKS}) == 70
    assert sum(t["tool"] is None for t in TASKS) == 10
    assert {t["tool"] for t in TASKS} - {None} == set(schemas)
    for task in TASKS:
        if task["tool"]:
            assert set(task["args"]) <= set(schemas[task["tool"]]["properties"]), task["id"]
        else:
            assert not task["args"]


def test_requests_do_not_copy_descriptions():
    text = " ".join(full + " ".join(args.values()) for _, full, args, _ in TOOLS.values())
    for task in TASKS:
        r = task["request"]
        assert not any(r[i:i + 12] in text for i in range(len(r) - 11)), task["id"]


def call(name, **args):
    return [(name, json.dumps(args, ensure_ascii=False))]


def test_grade():
    task = {"tool": "create_event", "args": {"title": "디자인", "date": "2026-12-30", "time": "09:00"}}
    good = {"title": "디자인 회의", "date": "2026-12-30", "time": "9:00"}
    assert run.grade(task, call("create_event", **good))[:2] == (True, True)
    for wrong in ({"date": "2026-12-31"}, {"time": "21:00"}, {"title": "회의"}, {"date": None}):
        assert run.grade(task, call("create_event", **{**good, **wrong}))[:2] == (True, False)
    assert run.grade(task, call("add_task", **good)) == (False, False, "add_task")
    assert run.grade(task, call("create_event", **good) * 2) == (False, False, "multiple")
    assert run.grade(task, [("create_event", "{깨짐")])[:2] == (True, False)
    assert run.grade(task, []) == (False, False, "none")
    none = {"tool": None, "args": {}}
    assert run.grade(none, []) == (True, True, "none")
    assert run.grade(none, call("search_notes", query="a"))[1] is False
    assert run.grade(none, [], "incomplete")[1] is False


def test_run_finishes_and_resumes(tmp_path, monkeypatch):
    seen = []
    by_request = {t["request"]: t for t in TASKS}

    def create(**kw):
        seen.append(kw)
        task = by_request[kw["input"]]
        output = []
        if task["tool"]:
            args = json.dumps(task["args"], ensure_ascii=False)
            output = [types.SimpleNamespace(type="function_call", name=task["tool"], arguments=args)]
        usage = types.SimpleNamespace(input_tokens=1000, output_tokens=50)
        return types.SimpleNamespace(model="fake", status="completed", usage=usage, output=output, output_text="")

    client = types.SimpleNamespace(responses=types.SimpleNamespace(create=create))
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=lambda: client))
    monkeypatch.setitem(sys.modules, "dotenv", types.SimpleNamespace(load_dotenv=lambda path: None))
    monkeypatch.setattr(run, "OUT", tmp_path)

    def main(*argv):
        monkeypatch.setattr(sys, "argv", ["run.py", *argv])
        run.main()

    main("--limit", "2")
    assert len(seen) == 8
    main()
    rows = run.read(tmp_path / "calls.jsonl")
    assert len(seen) == len(rows) == len({r["key"] for r in rows}) == 560
    assert collections.Counter(r["key"].split("/")[0] for r in rows) == {s: 140 for s in run.STYLES}
    assert seen[0]["store"] is False and seen[0]["tool_choice"] == "auto"
    main()
    main("--summary")
    assert len(seen) == 560
    result = json.loads((tmp_path / "result.json").read_text("utf-8"))
    assert result["styles"]["full"]["tool_and_args"] == 1.0
    assert result["differences"]["full-name"]["tool_and_args"] == {"mean": 0.0, "ci95": [0.0, 0.0]}


def test_goal_adds_only_instructions():
    assert run.STYLES["goal"][0] == "short" and run.STYLES["goal"][1].startswith(run.SYSTEM)
    assert not any(name in run.GOAL for name in TOOLS)


def test_budget_stops_before_calling(tmp_path):
    run.append(tmp_path / "calls.jsonl", {"usd": run.MAX_USD})
    with pytest.raises(SystemExit):
        run.Model(None, tmp_path / "calls.jsonl").ask("k", TASKS[0], run.SYSTEM, [])
