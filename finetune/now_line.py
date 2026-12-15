"""index.html의 nowLine()과 글자까지 똑같은 시각 안내. 사이트가 보내는 것과 같아야 하니까 한쪽을 고치면 다른 쪽도 고쳐."""
from datetime import datetime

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
    return s
