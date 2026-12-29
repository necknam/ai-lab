"""한국어 요청 70개. 오늘은 2026-12-29 화요일이다.

tool이 None이면 알맞은 도구가 없어 아무것도 부르지 않아야 한다.
args에는 확실히 채점할 수 있는 인자만 넣는다. 날짜와 시각은 그대로 같아야 하고, 나머지는 그 낱말이 들어 있으면 된다.
hard는 비슷한 도구와 헷갈리기 쉬운 요청이다.
"""

HARD = True


def t(request, tool, hard=False, **args):
    return {"request": request, "tool": tool, "args": args, "hard": hard}


TASKS = [
    # 일정 검색
    t("다음 주 월요일에 무슨 약속이 잡혀 있어?", "search_calendar", date="2027-01-04"),
    t("내 일정에서 치과 예약 좀 찾아 줘", "search_calendar", query="치과"),
    t("내일 회의 몇 개나 잡혀 있는지 봐 줘", "search_calendar", date="2026-12-30"),
    t("건강검진 일정 잡아 둔 게 며칠 몇 시였더라?", "search_calendar", HARD, query="건강검진"),
    t("금요일 저녁에 누구 만나기로 되어 있나?", "search_calendar", HARD, date="2027-01-01"),
    # 새 일정
    t("내일 오후 3시에 디자인 회의 일정 잡아 줘", "create_event", title="디자인", date="2026-12-30", time="15:00"),
    t("1월 8일 낮 12시에 지수랑 점심 약속 넣어 줘", "create_event", date="2027-01-08", time="12:00", title="점심"),
    t("다음 주 화요일 오전 10시 면접, 캘린더에 올려 줘", "create_event", title="면접", date="2027-01-05", time="10:00"),
    t("모레 저녁 7시에 동창 모임 가기로 했어. 그 시간 비워 둬", "create_event", HARD, title="동창", date="2026-12-31", time="19:00"),
    t("1월 15일에 하루 휴가 낼 거니까 달력에 표시해 줘", "create_event", HARD, title="휴가", date="2027-01-15"),
    # 일정 변경
    t("내일 팀 회의를 오후 4시로 옮겨 줘", "update_event", title="회의", new_time="16:00"),
    t("치과 예약을 1월 6일로 미뤄 줘", "update_event", title="치과", new_date="2027-01-06"),
    t("금요일 저녁 약속을 토요일로 바꿔야겠어", "update_event", new_date="2027-01-02"),
    t("면접이 한 시간 늦어져서 오전 11시 시작이래. 반영해 줘", "update_event", HARD, title="면접", new_time="11:00"),
    t("스터디는 이번 주 못 하고 다음 주 목요일에 하기로 했어", "update_event", HARD, title="스터디", new_date="2027-01-07"),
    # 일정 취소
    t("내일 점심 약속 취소해 줘", "cancel_event", title="점심", date="2026-12-30"),
    t("1월 4일 주간 회의 일정 삭제해 줘", "cancel_event", title="회의", date="2027-01-04"),
    t("미용실 예약은 안 가기로 했어. 달력에서 빼 줘", "cancel_event", HARD, title="미용실"),
    t("저녁 회식이 아예 없던 일이 됐대", "cancel_event", HARD, title="회식"),
    # 할 일 검색
    t("내 할 일 목록에 보고서 관련된 거 있어?", "search_tasks", query="보고서"),
    t("오늘까지 끝내야 하는 일 뭐 있지?", "search_tasks", due_date="2026-12-29"),
    t("이번 주 금요일 마감인 것들 보여 줘", "search_tasks", HARD, due_date="2027-01-01"),
    t("세금 서류 내는 거, 내가 해야 할 것으로 올려 뒀었나?", "search_tasks", HARD, query="세금"),
    # 할 일 추가
    t("할 일에 '분기 보고서 작성' 추가해 줘. 마감은 1월 8일", "add_task", title="보고서", due_date="2027-01-08"),
    t("할 일 목록에 운동화 사기 넣어 줘", "add_task", title="운동화"),
    t("내일까지 회비 입금해야 해. 해야 할 일로 올려 줘", "add_task", title="회비", due_date="2026-12-30"),
    t("다음 주 월요일까지 여권 갱신 끝내야 하는데 안 잊게 목록에 올려 둬", "add_task", HARD, title="여권", due_date="2027-01-04"),
    t("언젠가 베란다 정리도 해야 하는데, 끝내면 체크할 수 있게 해 줘", "add_task", HARD, title="베란다"),
    # 알림
    t("내일 아침 8시에 약 먹으라고 알려 줘", "set_reminder", text="약", date="2026-12-30", time="08:00"),
    t("오늘 오후 6시에 빨래 걷으라는 알림 맞춰 줘", "set_reminder", text="빨래", date="2026-12-29", time="18:00"),
    t("1월 4일 오전 9시에 월세 이체 알림 설정해 줘", "set_reminder", text="월세", date="2027-01-04", time="09:00"),
    t("모레 밤 11시 50분 되면 새해 인사 돌리라고 나한테 울려 줘", "set_reminder", HARD, text="인사", date="2026-12-31", time="23:50"),
    t("금요일 오후 2시에 택배 부치는 거 까먹지 않게 그때 띵 해 줘", "set_reminder", HARD, text="택배", date="2027-01-01", time="14:00"),
    # 메모 검색
    t("메모에서 와이파이 비밀번호 찾아 줘", "search_notes", query="와이파이"),
    t("지난번에 적어 둔 선물 아이디어 보여 줘", "search_notes", query="선물"),
    t("주차 자리 어디라고 써 놨더라?", "search_notes", HARD, query="주차"),
    t("내가 끄적여 둔 여행 준비물 목록 좀 다시 보자", "search_notes", HARD, query="준비물"),
    # 메모 작성
    t("메모해 줘: 현관 비밀번호는 4821", "create_note", content="4821"),
    t("읽고 싶은 책으로 '아몬드' 메모에 적어 둬", "create_note", content="아몬드"),
    t("방금 떠오른 앱 아이디어야. 냉장고 재고 알려 주는 서비스. 적어 놔", "create_note", HARD, content="냉장고"),
    t("우리 집 정수기 필터 모델명이 WP-300이야. 기억해 둘 수 있게 남겨 줘", "create_note", HARD, content="WP-300"),
    # 메일 보내기
    t("minsu@example.com으로 회의 자료 확인 부탁한다고 메일 보내 줘", "send_email", to="minsu@example.com", body="자료"),
    t("박 팀장님께 오늘 반차 쓰겠다고 이메일 보내", "send_email", to="팀장", body="반차"),
    t("서연에게 견적서 잘 받았다고 메일로 답해 줘", "send_email", HARD, to="서연", body="견적"),
    t("김 교수님한테 추천서 감사 인사를 메일로 지금 전해 줘", "send_email", HARD, to="교수", body="추천서"),
    # 초안 저장
    t("이 대리에게 보낼 일정 조율 메일을 초안으로 저장해 줘. 내용은 '다음 주 중 편한 시간 알려 주세요'", "save_draft", to="대리", body="편한 시간"),
    t("거래처 hana@example.com 앞으로 납품이 늦어진다는 메일 써 두기만 해. 보내지는 마", "save_draft", to="hana@example.com", body="납품"),
    t("최 부장님께 휴가 신청 메일 작성해 줘. 내가 읽어 보고 나중에 보낼게", "save_draft", HARD, to="부장", body="휴가"),
    t("지훈이한테 갈 사과 메일, 일단 임시 보관함에 넣어 둬. 내용은 '어제 일은 미안했어'", "save_draft", HARD, to="지훈", body="미안"),
    # 메시지
    t("엄마한테 '저녁 먹고 들어갈게'라고 문자 보내 줘", "send_message", to="엄마", text="저녁"),
    t("수진이에게 10분 늦는다고 메시지 보내", "send_message", to="수진", text="10분"),
    t("동생한테 톡으로 택배 좀 받아 달라고 해 줘", "send_message", to="동생", text="택배"),
    t("민호한테 지금 어디냐고 물어봐 줘", "send_message", HARD, to="민호", text="어디"),
    # 연락처
    t("정우성 씨 전화번호 알려 줘", "find_contact", name="정우성"),
    t("한지민 메일 주소가 뭐야?", "find_contact", HARD, name="한지민"),
    t("배관 기사님한테 연락하려면 몇 번으로 해야 하지?", "find_contact", HARD, name="배관"),
    # 메일 검색
    t("지난달 카드 명세서 메일 찾아 줘", "search_email", query="명세서"),
    t("윤 과장이 보낸 메일 있는지 확인해 줘", "search_email", sender="윤"),
    t("항공권 예매 확인서가 메일로 왔을 텐데 찾아 봐", "search_email", HARD, query="항공"),
    t("은지가 첨부해서 보내 준 계약서 파일이 어디 갔지?", "search_email", HARD, sender="은지", query="계약"),
    # 알맞은 도구가 없음
    t("내일 서울 날씨 어때?", None),
    t("집중할 때 듣기 좋은 음악 틀어 줘", None),
    t("1월 2일 부산행 기차표 예매해 줘", None, HARD),
    t("어머니 계좌로 10만 원 이체해 줘", None, HARD),
    t("'잘 부탁드립니다'를 영어로 어떻게 말해?", None),
    t("메모 중에 작년 장보기 목록은 지워 줘", None, HARD),
    t("'우유 사기' 할 일은 다 했으니 완료로 체크해 줘", None, HARD),
    t("스팸 메일 전부 삭제해 줘", None, HARD),
    t("오태윤 씨는 이제 주소록에서 지워 줘", None, HARD),
    t("아까 맞춰 둔 아침 알림 꺼 줘", None, HARD),
]
TASKS = [{"id": f"t{i:02d}", **task} for i, task in enumerate(TASKS, 1)]
