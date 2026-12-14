"""
Append the hand-written conversations in handmade/*.jsonl to train.jsonl (no API key needed).

Each line of handmade/<who>_*.jsonl is {"turns": [{"role": "user"|"assistant", "content": "..."}]}.
<who> picks the character sheet (CHARACTERS below), so the sample matches what the chat page sends.
handmade/generic_*.jsonl lines carry their own made-up sheet instead: {"character": {name, persona, example, must, ...}, "turns": [...]},
so the model learns to follow whatever sheet a person writes, not only the eight characters.
Characters in RENAME get a different name in each sample, so renaming them on the page still works.
Conversations that break the sheet (speech level, assistant talk, too long) are skipped, like make_data.py.

    python add_handmade.py --out train.jsonl            # append everything
    python add_handmade.py --check                      # only check, write nothing
"""
import argparse, json, random, sys
from pathlib import Path
import make_data as md

HERE = Path(__file__).resolve().parent
CHARACTERS = {"rina": "characters/rina.json", "killua": "characters/killua.json", "chiaki": "characters/chiaki.json",
              "taeo": "characters/taeo.json", "mikyung": "characters/mikyung.json",
              "jo": "characters/jo.json",
              "maki": "characters/maki.json", "nico": "characters/nico.json"}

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
    rows, report = [], {}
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
            rows += [md.to_sample(*renamed(who, c, turns, f"{f.name}:{n}"))] * a.repeat
    for who, r in report.items():
        print(who, {k: (len(v) if k == "ok" else v[:8]) for k, v in r.items()})
    if a.check:
        return
    with open(a.out, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{a.out}에 {len(rows)}개 붙였어.")

if __name__ == "__main__":
    main()
