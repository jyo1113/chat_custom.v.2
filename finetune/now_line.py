"""index.html의 nowLine()과 글자까지 똑같은 시각 안내. 사이트가 보내는 것과 같아야 하니까 한쪽을 고치면 다른 쪽도 고쳐."""
from datetime import datetime, timedelta

# 공휴일 (음력 공휴일은 해마다 따로). index.html의 HOLI와 같아야 해.
HOLI = {"1-1": "신정", "3-1": "삼일절", "5-5": "어린이날", "6-6": "현충일", "8-15": "광복절", "10-3": "개천절", "10-9": "한글날", "12-25": "크리스마스",
        "2026-9-24": "추석 연휴", "2026-9-25": "추석", "2026-9-26": "추석 연휴", "2027-2-5": "설날 연휴", "2027-2-6": "설날", "2027-2-7": "설날 연휴",
        "2027-5-13": "부처님 오신 날", "2027-9-14": "추석 연휴", "2027-9-15": "추석", "2027-9-16": "추석 연휴"}

def day_off(d):
    return HOLI.get(f"{d.year}-{d.month}-{d.day}") or HOLI.get(f"{d.month}-{d.day}") or ("주말" if d.weekday() >= 5 else "")

def ira(w):
    k = ord(w[-1]) - 0xAC00
    return w + ("이라" if 0 <= k < 11172 and k % 28 else "라")

DAY = [("아침", 5, 11), ("점심", 11, 14), ("저녁", 18, 21), ("밤", 21, 24)]

def now_line(at):
    """at: "2026-12-15T13" (날짜와 시)"""
    d = datetime.strptime(at, "%Y-%m-%dT%H")
    h = d.hour
    part = "새벽" if h < 6 else "오전" if h < 12 else "오후" if h < 18 else "저녁" if h < 21 else "밤"
    gone = ", ".join(n for n, s, e in DAY if e <= h)
    left = ", ".join(n for n, s, e in DAY if s > h)
    s = f"[지금 시각] 오늘은 {d.year}년 {d.month}월 {d.day}일 {'월화수목금토일'[d.weekday()]}요일이고, 지금은 {part} {h % 12 or 12}시쯤이야."
    if gone and left: s += f" 오늘 {gone}은 이미 지났고, {left}은 아직 안 왔어."
    elif gone: s += f" 오늘 {gone}은 이미 지났어."
    elif left: s += f" 오늘 {left}은 아직 안 왔어."
    if left: s += " 아직 안 온 때의 일은 앞으로 할 일로 말해."
    t = d + timedelta(days=1)
    o, n = day_off(d), day_off(t)
    if o: s += f" 오늘은 {ira(o)} 학교나 회사는 보통 쉬어."
    s += f" 내일은 {'월화수목금토일'[t.weekday()]}요일" + (f"이고 {ira(n)} 보통 쉬는 날" if n else "") + "이야."
    return s
