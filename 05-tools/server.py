"""가짜 개인 비서 도구 14개를 주는 MCP 서버(stdio). 실제로 바꾸는 일은 없고 받은 인자를 돌려준다.

  python server.py --style name|short|full   # 도구 설명을 어떻게 쓸지

이름과 인자 구조는 세 방식에서 같다. short는 한 문장, full은 긴 설명과 인자 설명까지 넣는다.
"""
import argparse
import asyncio
import json

import mcp_types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

STYLES = ("name", "short", "full")
DAY = "날짜. YYYY-MM-DD 형식"
CLOCK = "시각. 24시간제 HH:MM 형식"

# 이름: (한 문장, 긴 설명, {인자: 인자 설명}, 꼭 필요한 인자)
TOOLS = {
    "search_calendar": (
        "일정을 검색합니다.",
        "캘린더에 등록된 일정(약속, 회의, 예약)을 조회합니다. 언제 무엇이 잡혀 있는지 확인할 때 씁니다. "
        "마감이 있는 해야 할 일은 search_tasks, 적어 둔 글은 search_notes를 씁니다. 바꾸지는 않습니다.",
        {"query": "일정 제목에서 찾을 핵심 낱말", "date": "이 날의 일정만 찾음. " + DAY}, []),
    "create_event": (
        "새 일정을 만듭니다.",
        "캘린더에 새 일정을 등록합니다. 새 약속, 회의, 예약을 잡을 때 씁니다. 이미 있는 일정의 시간을 옮길 때는 "
        "update_event, 끝냈다고 표시할 해야 할 일은 add_task, 정한 시각에 알림만 받을 때는 set_reminder를 씁니다.",
        {"title": "일정 제목", "date": DAY, "time": CLOCK, "attendees": "함께하는 사람 이름 목록"}, ["title", "date"]),
    "update_event": (
        "일정을 변경합니다.",
        "이미 있는 일정의 날짜나 시각을 바꿉니다. 일정을 미루거나 당길 때 씁니다. 새로 잡을 때는 create_event, "
        "일정을 아예 없앨 때는 cancel_event를 씁니다. 제목으로 일정을 찾으므로 먼저 검색할 필요가 없습니다.",
        {"title": "바꿀 일정의 제목 낱말", "date": "지금 일정의 " + DAY, "new_date": "새 " + DAY,
         "new_time": "새 " + CLOCK}, ["title"]),
    "cancel_event": (
        "일정을 취소합니다.",
        "캘린더의 일정을 삭제합니다. 약속이나 회의를 안 하게 됐을 때 씁니다. 다른 때로 옮기는 것이면 "
        "update_event를 씁니다. 메모, 메일, 할 일, 알림은 지우지 못합니다.",
        {"title": "취소할 일정의 제목 낱말", "date": "그 일정의 " + DAY}, ["title"]),
    "search_tasks": (
        "할 일을 검색합니다.",
        "할 일 목록을 조회합니다. 남은 일이나 마감을 확인할 때 씁니다. 시각이 정해진 약속은 search_calendar, "
        "자유롭게 적어 둔 내용은 search_notes를 씁니다.",
        {"query": "할 일 제목에서 찾을 핵심 낱말", "due_date": "마감 " + DAY}, []),
    "add_task": (
        "할 일을 추가합니다.",
        "할 일 목록에 새 항목을 넣습니다. 끝내야 하고 완료 여부를 챙길 일에 씁니다. 정한 시각에 울려야 하면 "
        "set_reminder, 시간을 비워 두는 약속은 create_event, 기억해 둘 정보는 create_note를 씁니다.",
        {"title": "할 일 제목", "due_date": "마감 " + DAY}, ["title"]),
    "set_reminder": (
        "알림을 설정합니다.",
        "정한 날짜와 시각에 알림이 울리게 합니다. 그때 알려 달라고 할 때 씁니다. 울릴 필요 없이 목록에만 "
        "남기면 add_task, 사람들과의 약속은 create_event를 씁니다.",
        {"text": "알림에 보여 줄 내용", "date": DAY, "time": CLOCK}, ["text", "date", "time"]),
    "search_notes": (
        "메모를 검색합니다.",
        "저장해 둔 메모의 내용을 찾습니다. 적어 둔 정보(번호, 아이디어, 목록)를 다시 볼 때 씁니다. 약속은 "
        "search_calendar, 해야 할 일은 search_tasks, 주고받은 메일은 search_email을 씁니다.",
        {"query": "메모에서 찾을 핵심 낱말"}, ["query"]),
    "create_note": (
        "새 메모를 만듭니다.",
        "나중에 볼 정보를 메모로 적어 둡니다. 날짜에 맞춰 할 일이 아닌 내용에 씁니다. 완료를 챙길 일은 "
        "add_task, 누군가에게 보낼 메일 글은 save_draft를 씁니다.",
        {"content": "적을 내용", "title": "메모 제목"}, ["content"]),
    "send_email": (
        "메일을 보냅니다.",
        "이메일을 지금 바로 발송합니다. 메일을 보내라고 할 때 씁니다. 보내지 않고 써 두기만 하면 save_draft, "
        "문자나 메신저로 보내면 send_message를 씁니다.",
        {"to": "받는 사람 이름 또는 메일 주소", "subject": "제목", "body": "본문"}, ["to", "body"]),
    "save_draft": (
        "메일 초안을 저장합니다.",
        "이메일을 보내지 않고 임시 보관함에 저장합니다. 나중에 확인하고 보내겠다고 할 때 씁니다. 바로 보내면 "
        "send_email, 메일이 아닌 개인 기록은 create_note를 씁니다.",
        {"to": "받는 사람 이름 또는 메일 주소", "subject": "제목", "body": "본문"}, ["to", "body"]),
    "send_message": (
        "메시지를 보냅니다.",
        "문자나 메신저로 짧은 글을 바로 보냅니다. 문자, 톡, 메시지를 보내라고 할 때 씁니다. 이메일은 "
        "send_email을 씁니다. 전화를 걸지는 못합니다.",
        {"to": "받는 사람 이름", "text": "보낼 글"}, ["to", "text"]),
    "find_contact": (
        "연락처를 찾습니다.",
        "주소록에서 사람의 전화번호와 메일 주소를 찾습니다. 연락 방법을 물을 때 씁니다. 주고받은 메일의 내용은 "
        "search_email을 씁니다. 연락처를 새로 넣거나 고치지는 못합니다.",
        {"name": "찾을 사람 이름"}, ["name"]),
    "search_email": (
        "메일을 검색합니다.",
        "받은 메일과 보낸 메일을 찾습니다. 메일로 온 내용이나 첨부를 확인할 때 씁니다. 사람의 연락처는 "
        "find_contact, 직접 적어 둔 메모는 search_notes를 씁니다. 메일을 지우지는 못합니다.",
        {"query": "메일에서 찾을 핵심 낱말", "sender": "보낸 사람 이름"}, []),
}


def tool_list(style):
    out = []
    for name, (short, full, args, required) in TOOLS.items():
        props = {}
        for arg, text in args.items():
            props[arg] = {"type": "array", "items": {"type": "string"}} if arg == "attendees" else {"type": "string"}
            if style == "full":
                props[arg]["description"] = text
        schema = {"type": "object", "properties": props, "required": required, "additionalProperties": False}
        description = {"name": None, "short": short, "full": full}[style]
        out.append(types.Tool(name=name, description=description, input_schema=schema))
    return out


async def serve(style):
    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=tool_list(style))

    async def call_tool(ctx, params):
        echo = json.dumps({"tool": params.name, "arguments": params.arguments}, ensure_ascii=False)
        return types.CallToolResult(content=[types.TextContent(type="text", text=echo)])

    server = Server("assistant", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--style", choices=STYLES, required=True)
    asyncio.run(serve(p.parse_args().style))
