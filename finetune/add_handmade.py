"""
Append the hand-written conversations in handmade/*.jsonl to train.jsonl (no API key needed).

Each line of handmade/<who>_*.jsonl is {"turns": [{"role": "user"|"assistant", "content": "..."}]}.
<who> picks the character sheet (CHARACTERS below), so the sample matches what the chat page sends.
handmade/generic_*.jsonl lines carry their own made-up sheet instead: {"character": {name, persona, example, must, ...}, "turns": [...]},
so the model learns to follow whatever sheet a person writes, not only the eight characters.
A line may carry "at": "2026-12-15T13": the same time line the page sends (now_line.py) goes at the end of its prompt.
Old conversations that never mention time, school or work get a made-up time line too (about 4 in 5), because the page always sends one.
Characters in RENAME get a different name in each sample, so renaming them on the page still works.
Conversations that break the sheet (speech level, assistant talk, too long) are skipped, like make_data.py.

    python add_handmade.py --out train.jsonl            # append everything
    python add_handmade.py --check                      # only check, write nothing
"""
import argparse, json, random, re, sys
from datetime import date, timedelta
from pathlib import Path
import make_data as md
from now_line import now_line

HERE = Path(__file__).resolve().parent
CHARACTERS = {"rina": "characters/rina.json", "killua": "characters/killua.json", "chiaki": "characters/chiaki.json",
              "taeo": "characters/taeo.json", "mikyung": "characters/mikyung.json",
              "jo": "characters/jo.json",
              "maki": "characters/maki.json", "nico": "characters/nico.json",
              "subaru": "characters/subaru.json",
              "morgan": "characters/morgan.json"}

# characters whose name the person will likely change: each sample gets a different name,
# so the model learns the personality, not one fixed name. Given names keep the same 받침 pattern
# as the original so particles (야/아, 는/은) stay right.
RENAME = {
    "taeo":    {"full": "윤태오", "short": "태오", "given": ["태오", "지호", "도하", "서우", "주호", "하루", "우재", "이수", "시우", "재희"],
                "surname": ["윤", "강", "한", "서", "정", "최", "이", "박", "김", "임"]},
    "mikyung": {"full": "서미경", "short": "미경", "given": ["미경", "수정", "은영", "지영", "선영", "미정", "혜원", "소연", "정은", "미란"],
                "surname": ["서", "한", "윤", "강", "정", "최", "이", "박", "김", "오"]},
}

def renamed(who, c, turns, key):
    r = RENAME.get(who)
    if not r:
        return c, turns
    rng = random.Random(key)
    given, full = rng.choice(r["given"]), None
    full = rng.choice(r["surname"]) + given
    sub = lambda t: t.replace(r["full"], full).replace(r["short"], given) if isinstance(t, str) else t
    return {k: sub(v) for k, v in c.items()}, [{**t, "content": sub(t["content"])} for t in turns]

# anything that could disagree with a made-up clock: time of day, meals, dates, seasons, school and work
TIMED = re.compile(r"오늘|내일|모레|어제|그제|아침|점심|저녁|새벽|오전|오후|밤|낮|이따|아까|방금|요즘|요일|주말|평일|이번|다음|지난|작년|내년|올해|\d\s*시|[한두세네섯곱덟홉열]\s?시(?![가-힣])|시간|월|일찍|늦|자냐|자니|자\?|잘\s?자|졸|잠|깼|일어났|"
                   r"춥|추워|추운|더워|덥|더운|여름|겨울|봄|가을|눈 ?[오와]|눈이|단풍|벚꽃|크리스마스|생일|명절|설날|추석|휴일|방학|학교|수업|강의|급식|시험|회사|출근|퇴근|야근|알바|영업|손님|가게|마감|해 ?[질뜨떴졌]|햇[볕살]|별 ?보|밥|끼니|야식")

def made_up_time(turns, key):
    """A plausible afternoon or evening for a conversation that says nothing about time, or None."""
    if TIMED.search("\n".join(t["content"] for t in turns)):
        return None
    rng = random.Random("at:" + key)
    if rng.random() < 0.2:
        return None
    return f"{date(2026, 9, 1) + timedelta(rng.randrange(365))}T{rng.choice([13, 14, 15, 16, 17, 18, 19, 20, 21, 22]):02d}"

def load_char(who):
    return json.loads((HERE / CHARACTERS[who]).read_text(encoding="utf-8"))["characters"][0]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="train.jsonl")
    ap.add_argument("--repeat", type=int, default=1, help="how many times each conversation is added")
    ap.add_argument("--only", default="", help="comma-separated character keys, e.g. rina,killua")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    want = set(filter(None, a.only.split(",")))
    rows, report, timed = [], {}, {"직접 쓴 시각": 0, "지어 넣은 시각": 0}
    for f in sorted((HERE / "handmade").glob("*.jsonl")):
        who = f.stem.split("_")[0]
        if (who not in CHARACTERS and who != "generic") or (want and who not in want):
            continue
        c = None if who == "generic" else load_char(who)
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                turns = row["turns"]
                if who == "generic":
                    c = {"split": True, **row["character"]}
                    assert (c.get("name") or "").strip() and (c.get("persona") or "").strip()
                assert turns and turns[0]["role"] == "user" and turns[-1]["role"] == "assistant"
                assert all(t["role"] == ("user", "assistant")[i % 2] and t["content"].strip() for i, t in enumerate(turns))
            except Exception:
                report.setdefault(who, {}).setdefault("broken line", []).append(f"{f.name}:{n}"); continue
            why = md.check(c, turns)
            if why:
                report.setdefault(who, {}).setdefault(why, []).append(f"{f.name}:{n}"); continue
            report.setdefault(who, {}).setdefault("ok", []).append(n)
            sample = md.to_sample(*renamed(who, c, turns, f"{f.name}:{n}"))
            at = row.get("at")
            timed["직접 쓴 시각"] += bool(at)
            if not at:
                at = made_up_time(turns, f"{f.name}:{n}")
                timed["지어 넣은 시각"] += bool(at)
            if at:
                sample["messages"][0]["content"] += "\n\n" + now_line(at)
            rows += [sample] * a.repeat
    for who, r in report.items():
        print(who, {k: (len(v) if k == "ok" else v[:8]) for k, v in r.items()})
    print(timed)
    if a.check:
        return
    with open(a.out, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{a.out}에 {len(rows)}개 붙였어.")

if __name__ == "__main__":
    main()
