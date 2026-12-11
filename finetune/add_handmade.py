"""
Append the hand-written conversations in handmade/*.jsonl to train.jsonl (no API key needed).

Each line of handmade/<who>_*.jsonl is {"turns": [{"role": "user"|"assistant", "content": "..."}]}.
<who> picks the character sheet (CHARACTERS below), so the sample matches what the chat page sends.
Conversations that break the sheet (speech level, assistant talk, too long) are skipped, like make_data.py.

    python add_handmade.py --out train.jsonl            # append everything
    python add_handmade.py --check                      # only check, write nothing
"""
import argparse, json, sys
from pathlib import Path
import make_data as md

HERE = Path(__file__).resolve().parent
CHARACTERS = {"rina": "rina_character.json", "killua": "characters/killua.json", "chiaki": "characters/chiaki.json",
              "taeo": "characters/taeo.json", "mikyung": "characters/mikyung.json"}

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
        if who not in CHARACTERS or (want and who not in want):
            continue
        c = load_char(who)
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                turns = json.loads(line)["turns"]
                assert turns and turns[0]["role"] == "user" and turns[-1]["role"] == "assistant"
                assert all(t["role"] == ("user", "assistant")[i % 2] and t["content"].strip() for i, t in enumerate(turns))
            except Exception:
                report.setdefault(who, {}).setdefault("broken line", []).append(f"{f.name}:{n}"); continue
            why = md.check(c, turns)
            if why:
                report.setdefault(who, {}).setdefault(why, []).append(f"{f.name}:{n}"); continue
            report.setdefault(who, {}).setdefault("ok", []).append(n)
            rows += [md.to_sample(c, turns)] * a.repeat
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
