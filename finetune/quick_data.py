"""
v5_train.jsonl에서 이번에 새로 쓰거나 고친 대화만 뽑아 v5_quick.jsonl을 만든다 (v2.2에 이어서 짧게 학습할 때).
시각 안내가 있는 대화 + 리나짱 보드가 나오는 대화를 다 넣고, 배운 걸 잊지 않게 예전 대화를 섞어 2,000개로 맞춘다.

    python quick_data.py v5_train.jsonl v5_quick.jsonl
"""
import json, random, sys

src, out = sys.argv[1:3]
lines = [l for l in open(src, encoding="utf-8") if l.strip()]
def changed(l):
    m = json.loads(l)["messages"]
    return "[지금 시각]" in m[0]["content"] or any(t["role"] == "assistant" and "리나짱 보드" in t["content"] for t in m)
new = [l for l in lines if changed(l)]
old = [l for l in lines if not changed(l)]
rng = random.Random(3407)
rows = new + rng.sample(old, max(0, 2000 - len(new)))
rng.shuffle(rows)
open(out, "w", encoding="utf-8").writelines(rows)
print("새 대화·고친 대화", len(new), "+ 예전 대화", len(rows) - len(new), "=", len(rows))
