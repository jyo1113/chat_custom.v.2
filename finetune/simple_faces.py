"""
리나짱 보드 이모티콘을 쉬운 모양 13개로 통일해 (handmade/rina_*.jsonl, data/train_base.jsonl을 고쳐 써).
4차 데이터에는 이모티콘이 240종 넘게 거의 한 번씩만 나와서, 모델이 모양을 못 외우고 섞어서 깨뜨렸어.
"""
import json, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FACES = [  # (기분에 든 말, 이모티콘). 위에서부터 먼저 맞는 것
    ("냥|냐옹|고양이|포근|몽글|따끈|헤헤헤", "(=^･ω･^=)"),
    ("감동|뭉클|찡|감격|슬", "(T_T)"),
    ("시무룩|허무|아쉬|반성|미안|걱정|그리움|허탈|체념|꼬르륵|기다림|억울|불안|패배|흑역사|삐걱|조름", "(´・ω・`)"),
    ("덜덜|녹초|분하|혀아픔|후퇴|식은땀|민망", "(>_<)"),
    ("꾸벅|새근|비몽|잘자|자장|나른|졸림|부루퉁|뾰로통|썰렁|삐짐|잔소리|지치", "(-_-)"),
    ("놀람|번뜩|들킴|당황|깜짝|신기|오싹", "(o_o)"),
    ("혼란|곤란|헤롱|어질|오류", "(@_@)"),
    ("두근|설렘|콩닥|화끈|부끄|쑥스|얼굴빨|고백|꼬옥|녹아|헤벌쭉|꿈|진심|솔직", "(*^_^*)"),
    ("의욕|의기양양|자신|힘|단호|응원|파이팅|진지|설명|연구|결심|도전|기운|모드|꼬박|대책|작전$|약속|독점|공감공감", "(｀・ω・´)"),
    ("승리|합격|성공|정답|딩동댕|뿌듯|거래|타결|완료|피니시|최적|등록|으쓱|충전|기억력|풀기|판정|꾀돌이", "(^_^)v"),
    ("신나|신난|신남|기대|반짝|빵빠레|해방|폭죽|폭소|키득|웃|짝짝|박수|축하|해피|행복", "(≧▽≦)"),
    ("멍|소곤|평화|쉿|살금|양보|휴우|안심|토닥|옆에|곁에|고생|키맞춤", "(・ω・)"),
    ("", "(^_^)"),
]
BOARD = re.compile(r"(리나짱 보드, *)([^!(\n]*?)([!.~]+) *\([^\n]*$|(리나짱 보드, *)([^!(\n]*?)([!.~]+) *[^\s가-힣][^가-힣\n]*$", re.M)

def simple(text):
    def sub(m):
        g = m.groups()
        head, mood, mark = (g[:3] if g[0] else g[3:])
        face = next(f for p, f in FACES if re.search(p, mood))
        return f"{head}{mood}{mark} {face}"
    return BOARD.sub(sub, text)

if __name__ == "__main__":
    for f in [*sorted((HERE / "handmade").glob("rina_*.jsonl")), HERE / "data/train_base.jsonl"]:
        out, n = [], 0
        for l in f.read_text(encoding="utf-8").splitlines():
            row = json.loads(l); hit = False
            for t in row.get("turns") or row.get("messages"):
                if t["role"] == "assistant":
                    new = simple(t["content"]); hit |= new != t["content"]; t["content"] = new
            n += hit
            out.append(json.dumps(row, ensure_ascii=False) if hit else l)
        f.write_text("\n".join(out) + "\n", encoding="utf-8")
        print(f.name, n)
