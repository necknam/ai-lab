"""AI가 쓴 코드를 따로 띄운 프로세스에서 시험한다."""
import ast
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
TIMEOUT = 15
BANNED = {"open", "exec", "eval", "compile", "input", "breakpoint", "globals", "locals", "vars", "getattr",
          "setattr", "delattr", "exit", "quit", "__import__", "__builtins__", "__loader__", "__spec__"}


def problem(code):
    """실행하면 안 되는 코드면 그 이유. 원래 코드는 import도 파일 접근도 쓰지 않는다."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as e:
        return f"문법 오류: {e}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return "import는 쓸 수 없습니다"
        if isinstance(node, ast.Name) and node.id in BANNED:
            return f"{node.id}은(는) 쓸 수 없습니다"
        if isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr != "__init__":
            return f"{node.attr}은(는) 쓸 수 없습니다"
    return None


def _run(args, cwd):
    # API 키가 든 환경 변수는 넘기지 않는다.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", *args], cwd=cwd, env=env, timeout=TIMEOUT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=flags)
    except subprocess.TimeoutExpired:
        return None, f"{TIMEOUT}초 안에 끝나지 않음"
    return r.returncode, r.stdout + r.stderr


def visible(module, code):
    """보이는 테스트. (통과 여부, 실패한 테스트 이름, AI에게 보여 줄 결과)"""
    bad = problem(code)
    if bad:
        return False, [bad], bad
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / f"{module}.py").write_text(code, "utf-8")
        test = f"test_{module}.py"
        (Path(d) / test).write_text((HERE / "tests" / test).read_text("utf-8"), "utf-8")
        status, out = _run(["-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "--rootdir", ".", test], d)
    if status not in (0, 1, 2, None):
        raise RuntimeError(f"pytest를 실행하지 못함: {out[-500:]}")
    failed = sorted(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M))
    return status == 0, failed or ([] if status == 0 else ["실행 실패"]), out[-6000:]


def hidden(module, code):
    """숨긴 검사까지 통과하는지. AI에게는 결과를 알려 주지 않는다."""
    if problem(code):
        return False
    with tempfile.TemporaryDirectory() as d:
        new = Path(d) / "new.py"
        new.write_text(code, "utf-8")
        return _run([str(HERE / "hidden.py"), str(HERE / "code" / f"{module}.py"), str(new)], d)[0] == 0
