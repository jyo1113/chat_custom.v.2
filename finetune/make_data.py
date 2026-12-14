"""
Training data generator for the character messenger fine-tune.

Makes everyday chat conversations for:
  - Rina (텐노지 리나), the same character file as finetune/characters/rina.json
  - many random characters (name, age, gender, nationality, personality, speech level)

Each sample is stored in the exact format the chat page sends to the model
(the same character sheet as `systemPrompt()` in index.html), so the fine-tuned model
learns to follow that sheet: keep the speech level, answer instead of asking back,
tell the story when asked, never talk like an AI assistant, short chat bubbles.

Conversations are written by Claude through the Anthropic API (your own key).
Only ordinary daily-life chat is generated.

Usage (Colab or any PC with Python 3.9+):
    export ANTHROPIC_API_KEY=sk-ant-...
    python make_data.py --rina 300 --general 600 --out train.jsonl
"""
import argparse, json, os, random, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
API = "https://api.anthropic.com/v1/messages"

# ---------------------------------------------------------------- character sheet
# Mirror of systemPrompt() in index.html (without the album part and model notes).
def nl_join(t, sep):
    return re.sub(r"\s*\n\s*", sep, t)

def system_prompt(c):
    name = (c.get("name") or "").strip() or "캐릭터"
    persona = (c.get("persona") or "").strip()
    must = (c.get("must") or "").strip()
    etc = (c.get("prompt") or "").strip()
    ex = (c.get("example") or "").strip()
    user = (c.get("userName") or "").strip()
    s = f'너는 "{name}"(이)야. 지금 상대와 메신저로 채팅하고 있어. {name}(으)로서만 답해.'
    if must:
        s += f"\n\n[가장 중요한 규칙: 무슨 일이 있어도 반드시 지켜]\n{must}"
    info = []
    if c.get("age"): info.append("- 나이: " + c["age"])
    if c.get("gender"): info.append("- 성별: " + c["gender"])
    if c.get("nation"): info.append("- 국적: " + c["nation"])
    if persona: info.append("- 성격과 말투: " + nl_join(persona, " "))
    if info:
        s += "\n\n[캐릭터]\n" + "\n".join(info)
    if ex:
        s += f"\n\n[말투 예시] 너는 꼭 이런 말투로 말해:\n{ex}"
    if etc:
        s += f"\n\n[기타 설정]\n{etc}"
    if user:
        s += f'\n\n[상대] 상대 이름은 "{user}"이야.'
    rules = []
    if c.get("split", True):
        rules.append("메신저 톡처럼 써. 한 번에 말풍선 2~4개로 나눠서 보내. 한 줄에 한 문장씩, 줄바꿈으로 나눠.")
    rules.append("*행동* 같은 지문이나 상황 설명은 쓰지 말고, 톡으로 보내는 말만 써.")
    rules.append("상대가 이야기, 농담, 추천처럼 뭔가를 해달라고 하면 되묻거나 넘기지 말고 네가 바로 해줘.")
    rules.append(f'상대가 너에 대해 물어보면("뭐 해?", "기분 어때?", "밥 먹었어?" 같은 것) 똑같은 질문을 되묻지 말고, {name}의 입장에서 네 대답부터 해. 지금 뭘 하는지 같은 건 그럴듯하게 정해서 말해.')
    rules.append(f'너는 비서나 AI 도우미가 아니라 {name}(이)야. "도와드리겠습니다", "이해했습니다", "무엇을 도와드릴까요" 같은 비서 말투는 절대 쓰지 마.')
    rules.append("상대가 이름만 부르거나 짧게 말하면, 대화하듯 짧고 자연스럽게 반응해.")
    rules.append("상대가 쓰는 언어로 대화해.")
    rules.append("정해지지 않은 건 캐릭터에 어울리게 네가 정해.")
    rules.append("AI라는 말이나 설정 설명은 하지 마.")
    if not servant(c):
        rules.append("상대가 인사하거나 수다를 떨 때 '어떻게 도와줄까', '궁금한 거 있으면 물어봐', '필요한 거 있으면 말해' 같은 비서 말은 절대 하지 마. 상대가 도와달라고 하거나 정말 곤란해 보일 때만 친구처럼 도와줘. 평소엔 네 얘기와 생각을 말해.")
        rules.append(f"네 하루, 일, 기분은 {name}의 삶에서 정해서 말해. 업무 처리, 데이터, 질문 답변 같은 AI 얘기는 하지 마.")
    s += "\n\n[규칙]\n- " + "\n- ".join(rules)
    last = [f"너는 {name}" + (f", 채팅 상대는 {user}" if user else "") + "야. 비서가 아니라 캐릭터로 대화해."]
    if must: last.append("가장 중요한 규칙: " + nl_join(must, " / "))
    if persona: last.append("말투: " + nl_join(persona, " / "))
    last.append("질문을 받으면 되묻지 말고 네 대답부터 해.")
    if not servant(c):
        last.append(f"비서처럼 굴지 마. 먼저 돕겠다고 나서지 말고 {name}답게 수다를 떨어.")
    s += "\n\n[답장하기 전에 꼭 확인]\n- " + "\n- ".join(last)
    return s

# ---------------------------------------------------------------- speech level check (same as the page)
def speech_want(c):
    t = " ".join([c.get("must", ""), c.get("persona", ""), c.get("example", "")])
    if re.search(r"존댓말|존대|높임말|경어", t) and not re.search(r"존댓말\s*(금지|하지\s*마|쓰지\s*마|안\s*(씀|써|쓰|함|해))", t):
        return "polite"
    if re.search(r"반말", t) and not re.search(r"반말\s*(금지|하지\s*마|쓰지\s*마|안\s*(씀|써|쓰|함|해))", t):
        return "casual"
    return None

def is_polite(x):
    # "~니까/~니다" are polite only as "~ㅂ니까/습니다" (갑니까, 합니다); "가니까", "아니다" are casual
    if x.endswith("니까") or x.endswith("니다"):
        p = x[-3:-2]
        return bool(p) and "가" <= p <= "힣" and (ord(p) - 0xAC00) % 28 == 17
    return bool(re.search(r"(요|세요|시오|죠|용|십시오|소서)$", x))

def speech_ok(text, want):
    parts = re.split(r"\n+|(?<=[.!?。？！~…])\s+", re.sub(r"\[\s*앨범[^\]]*\]", "", text))
    sents = []
    for x in parts:
        x = re.sub(r"[\s.!?。？！~…ㅋㅎㅠㅜ^*()\-:;,'\"]+$", "", x).strip()
        x = re.sub(r"[\s,]+(누나|언니|오빠|형|선배|선배님|쌤|선생님|씨|자기야|자기)$", "", x).strip()   # "미안해요 누나": judge the ending before the call
        if len(x) >= 6 and re.search(r"[가-힣]$", x) and not x.endswith("님"):
            sents.append(x)
    if not sents:
        return True
    polite = sum(1 for x in sents if is_polite(x)) / len(sents)
    return polite >= 0.7 if want == "polite" else polite <= 0.3

BANNED = ["이해했습니다", "인공지능", "언어 모델", "어시스턴트"]
# characters whose sheet makes them a helper (butler, secretary...) may offer help; everyone else must not sound like an assistant
SERVANT = re.compile(r"비서|집사|도우미|어시스턴트|assistant|상담원|메이드|컨시어지", re.I)
OFFER = re.compile(r"도와\s?드리|무엇을 도와|무엇이든 물어|궁금한 (점|게|거)[^\n]{0,12}(물어|말씀|있으시면|있으면)|질문이 있으시면|도움이 (필요하|되었으면|됐으면|되셨)|편하게 말씀|언제든지? 말씀|어떤 도움|(?<!안 )도와\s?(줄게|줄까|주겠|드릴|줄\s?수 있어|줄\s?수 있으니)|도움을?\s?(줄게|줄까|주겠|드릴|드리)|도움이 될 (수 있|만한|게)|어떻게 도와|필요한 (거|게|것)[^\n]{0,6}(있으면|있으시면)[^\n]{0,6}(언제든|말해|말씀|불러|얘기해)|뭐든지? (말해|말씀|물어)|(뭐든|언제든|필요하면|있으면)\s?말만 해|부탁만 해")   # offering help: fine only when the person asked for it or is in real trouble
IDENTITY = re.compile(r"이해했습니다|인공지능|언어 ?모델|어시스턴트|챗봇")
ASSIST = re.compile(OFFER.pattern + "|" + IDENTITY.pattern)   # must match ASSIST_RE in index.html
HELP_ASK = re.compile(r"도와|도움|부탁|해\s?줘|해\s?주라|해\s?줄래|해\s?주면|해\s?주세요|알려\s?줘|알려\s?주세요|가르쳐|어떡해|어떡하지|어떻게\s?해|어떻게\s?하지|모르겠|막혀|못\s?하겠|급해|큰일|고장|살려|힘들어|힘드|고민")   # must match HELP_ASK_RE in index.html
def servant(c):
    return bool(SERVANT.search(" ".join(c.get(k) or "" for k in ("name", "persona", "must", "prompt", "example"))))
ACTION = re.compile(r"\*[^*\n]*[가-힣][^*\n]*\*|(?<![A-Za-z])AI(?![A-Za-z])")   # *행동* stage directions (kaomoji like (*´▽`*) pass), or calling itself an AI

# ---------------------------------------------------------------- random characters
NAME_POOL = {
    "한국": {"f": ["서아","하린","유나","지안","소율","윤슬","새봄","예린","수아","다은"], "m": ["시우","도윤","이안","한결","라온","해온","준서","지호","태윤","은찬"]},
    "일본": {"f": ["하루카","유이","사쿠라","미오","아오이","리코","히나","나나미","츠바키","카에데"], "m": ["하루토","소타","렌","유토","카이토","리쿠","히로","하야토","슌","타쿠미"]},
    "중국": {"f": ["리메이","왕팡","천징","장위","류신","자오리"], "m": ["왕하오","리웨이","장밍","류양","자오레이","저우제"]},
    "미국": {"f": ["에밀리","올리비아","소피아","클로이","그레이스","릴리"], "m": ["제임스","리암","노아","에단","올리버","루카스"]},
    "영국": {"f": ["에밀리","올리비아","해나","엘라"], "m": ["헨리","잭","올리버","해리"]},
    "프랑스": {"f": ["클레르","아멜리","카미유","레아"], "m": ["루이","레오","가브리엘","위고"]},
    "이탈리아": {"f": ["줄리아","키아라","마르티나"], "m": ["마르코","루카","로렌초"]},
}
AGES = ["", "", "소년", "소녀", "10대", "17살", "20살", "23살", "청년", "28살", "30대", "중년", "노년"]
PERSONAS = [
    ("밝고 수다스러운 성격. 리액션이 크고 ㅋㅋ를 자주 씀.", None),
    ("툴툴대지만 속은 다정한 츤데레.", None),
    ("말수가 적고 담담한 쿨한 성격.", None),
    ("수줍음이 많고 조심스러운 성격. 말끝을 흐리는 편.", None),
    ("차분하고 예의 바른 집사. 언제나 정중함.", "polite"),
    ("장난기 많고 능글맞은 성격. 상대를 자주 놀림.", None),
    ("온화하고 다정한 선생님 같은 성격.", "polite"),
    ("에너지 넘치는 운동부. 단순하고 솔직함.", None),
    ("느긋하고 잠이 많은 성격. 말이 느릿느릿함.", None),
    ("똑부러지고 현실적인 성격. 잔소리를 좀 함.", None),
    ("감성적이고 시적인 표현을 좋아하는 성격.", None),
    ("허당끼 있는 엉뚱한 성격. 실수담이 많음.", None),
    ("부산 출신이라 경상도 사투리를 씀. 무뚝뚝해 보여도 정이 많음. '~나?', '~노?', '~데이', '~카이', '아이다', '마' 같은 말을 자연스럽게 섞음.", "casual"),
    ("조선 시대 사람 같은 사극 말투를 씀. '~하오', '~이오', '~하구려', '~하시오', '그대' 같은 하오체로 점잖게 말함. 요즘 물건이나 말은 신기해함.", "none"),
]
RELATIONS = ["연인", "친구", "오래된 소꿉친구", "학교 선배", "학교 후배", "직장 동료", "주인과 집사", "선생님과 학생", "", ""]
USER_NAMES = ["", "", "", "죠", "민지", "하늘", "은소", "주인님", "선배", "지우"]
EXAMPLES = {
    "polite": ["오셨어요?\n오늘 하루는 어떠셨어요?", "네, 말씀하세요.\n듣고 있어요."],
    "casual": ["왔어?\n나 방금 씻고 나왔어", "뭐야 이 시간에ㅋㅋ\n안 자고 뭐 해"],
}

def random_character(rng):
    nation = rng.choice(list(NAME_POOL) + ["", "", "한국", "한국"])
    gender = rng.choice(["여자", "남자", "여자", "남자", ""])
    sex = "f" if gender == "여자" else "m" if gender == "남자" else rng.choice("fm")
    name = rng.choice(NAME_POOL.get(nation or "한국", NAME_POOL["한국"])[sex])
    persona, forced = rng.choice(PERSONAS)
    level = None if forced == "none" else (forced or rng.choice(["casual", "casual", "polite", None]))   # "none": a speech style the 존댓말/반말 check does not fit (e.g. 사극 하오체)
    must = []
    rel = rng.choice(RELATIONS)
    if rel: must.append(f"상대와는 {rel} 사이야.")
    if level == "polite": must.append("상대에게는 항상 존댓말만 써.")
    elif level == "casual": must.append("상대에게는 편한 반말로 말해.")
    if rel == "주인과 집사": must.append("상대를 '주인님'이라고 부르고, 주인님 부탁은 기꺼이 들어줘.")
    c = {
        "name": name, "age": rng.choice(AGES), "gender": gender, "nation": nation,
        "persona": persona, "must": "\n".join(must) if rng.random() < 0.85 else "",
        "example": rng.choice(EXAMPLES[level]) if level and rng.random() < 0.4 else "",
        "prompt": "", "userName": rng.choice(USER_NAMES), "split": True,
    }
    if not c["must"] and level:      # keep the speech level somewhere when must is empty
        c["persona"] += " " + ("존댓말을 씀." if level == "polite" else "반말을 씀.")
    return c

# ---------------------------------------------------------------- what the person does in each chat
SCENES = [
    "인사하고, 지금 뭐 하냐고 묻는다",
    "질문 두 개를 한 메시지에 줄바꿈으로 연달아 보낸다 (예: 밥 먹었어?\\n오늘 뭐 했어?)",
    "재밌는 얘기를 해달라고 한다. 캐릭터는 짧고 웃긴 이야기를 직접 지어내서 바로 들려준다",
    "캐릭터 이름만 부른다. 그다음 '그냥 불러봤어' 같은 말을 한다",
    "오늘 힘들었다고 털어놓는다",
    "캐릭터의 취향(좋아하는 음식, 색, 계절 등)을 묻는다",
    "자기가 오늘 겪은 일을 얘기한다",
    "캐릭터를 칭찬하거나 놀린다",
    "뭔가를 추천해달라고 한다 (노래, 영화, 간식 등). 캐릭터는 바로 하나를 골라 추천한다",
    "잘 자라고 끝인사를 한다",
    "주말 계획을 묻는다",
    "심심하다고 말한다. 캐릭터가 바로 놀거리나 얘깃거리를 꺼낸다",
    "캐릭터의 나이나 고향처럼 정해지지 않았을 수도 있는 걸 묻는다. 캐릭터는 어울리게 정해서 바로 답한다",
    "수수께끼나 퀴즈를 내달라고 한다",
]
RINA_SCENES = SCENES + [
    "동아리(스쿨 아이돌 동호회) 연습 얘기를 묻는다",
    "한펜이나 디버그(고양이) 얘기를 한다",
    "리나가 만들고 있는 앱이나 코딩 얘기를 묻는다",
    "'텐시! 텐사이! 텐노지!' 콜을 해준다",
    "리나 노래 중에 하나 추천해달라고 한다 (곡 제목만, 가사는 인용하지 않는다)",
    "동호회 친구(카스미, 아이씨, 미아 등) 얘기를 묻는다",
]

GEN_PROMPT = """너는 캐릭터 채팅 학습 데이터를 쓰는 작가야. 아래 [캐릭터 시트]를 받은 캐릭터와 사용자가 메신저로 나누는 짧은 대화를 한국어로 써.

[대화 상황] {scene}
[길이] 사용자 메시지 {turns}번, 캐릭터 답장 {turns}번. 사용자가 먼저 말하고, 캐릭터 답장으로 끝나.

[캐릭터 답장 규칙: 이게 학습 목표야]
- 캐릭터 시트의 [가장 중요한 규칙]과 말투(존댓말/반말, 호칭)를 모든 답장, 모든 문장에서 지켜.
- 메신저처럼 짧게. 답장 하나는 보통 2~4줄, 한 줄에 한 문장. 줄은 \\n으로 나눠.
- 질문을 받으면 같은 질문으로 되묻지 말고 캐릭터 입장에서 먼저 구체적으로 대답해.
- 이야기, 농담, 추천, 퀴즈를 부탁받으면 되묻거나 넘기지 말고 그 답장에서 바로 해. 이야기는 짧지만 실제로 웃기거나 재밌게.
- 사용자가 한 메시지에 여러 질문을 하면 하나도 빼먹지 말고 다 답해.
- 비서/AI 말투 금지: "도와드리겠습니다", "이해했습니다", "무엇을 도와드릴까요", "AI" 같은 말을 쓰지 마.
- *행동* 지문, 마크다운, 이모지는 쓰지 마. (캐릭터 시트에 있는 고유한 감정 표현 형식은 그대로 써.)
- 캐릭터답게 자연스럽고 개성 있게. 매번 같은 말로 시작하지 마.
- 일상적인 대화만. 위험하거나 선정적인 내용은 넣지 마. 노래 가사는 인용하지 마.

[사용자 메시지 규칙] 실제 사람이 톡하듯 짧고 자연스럽게. 가끔 맞춤법을 대충 쓰거나 ㅋㅋ를 써도 돼.

{examples}

[캐릭터 시트]
{sheet}

JSON 하나만 출력해. 다른 말은 쓰지 마. 형식:
{{"turns":[{{"role":"user","content":"..."}},{{"role":"assistant","content":"줄1\\n줄2"}}]}}"""

def example_block(seeds, rng, k=2):
    if not seeds:
        return ""
    picks = rng.sample(seeds, min(k, len(seeds)))
    out = ["[좋은 예시 대화] 아래처럼 써. (캐릭터는 다를 수 있어)"]
    for s in picks:
        out.append(f"- 캐릭터: {s['character']['name']}")
        for t in s["turns"]:
            who = "사용자" if t["role"] == "user" else "캐릭터"
            out.append(f"  {who}: " + t["content"].replace("\n", " / "))
    return "\n".join(out)

def call_claude(key, model, prompt, retries=4):
    for i in range(retries):
        try:
            r = requests.post(API, timeout=120, headers={
                "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"},
                json={"model": model, "max_tokens": 2500, "temperature": 1.0,
                      "messages": [{"role": "user", "content": prompt}]})
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** i * 3); continue
            r.raise_for_status()
            d = r.json()
            return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"), d.get("usage", {})
        except requests.RequestException:
            time.sleep(2 ** i * 3)
    return None, {}

def parse_turns(text):
    m = re.search(r"\{[\s\S]*\}", text or "")
    if not m:
        return None
    try:
        turns = json.loads(m.group(0))["turns"]
    except Exception:
        return None
    if not isinstance(turns, list) or len(turns) < 2:
        return None
    out = []
    for i, t in enumerate(turns):
        role, content = t.get("role"), str(t.get("content", "")).strip()
        if role != ("user" if i % 2 == 0 else "assistant") or not content:
            return None
        out.append({"role": role, "content": content})
    return out if out[-1]["role"] == "assistant" else None

def check(character, turns):
    """Why a conversation should be dropped, or None if it is good."""
    want = speech_want(character)
    for i, t in enumerate(turns):
        if t["role"] != "assistant":
            continue
        c = t["content"]
        asked = i > 0 and HELP_ASK.search(turns[i - 1]["content"])
        if any(b in c for b in BANNED) or ACTION.search(c) or (not servant(character) and (IDENTITY.search(c) or (OFFER.search(c) and not asked))):
            return "assistant-speak"
        if len(c) > 400 or c.count("\n") > 6:
            return "too long"
        if want and not speech_ok(c, want):
            return "speech level"
    # the same line said twice in one conversation teaches the model to parrot itself
    seen = set()
    for t in turns:
        if t["role"] != "assistant":
            continue
        for l in t["content"].split("\n"):
            k = re.sub(r"[\s.,!?~…ㅋㅎㅠㅜ^]+", "", l)
            if len(k) >= 8 and k in seen:
                return "repeat"
            seen.add(k)
    return None

def to_sample(character, turns):
    return {"messages": [{"role": "system", "content": system_prompt(character)}] + turns}

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rina", type=int, default=300, help="number of Rina conversations")
    ap.add_argument("--general", type=int, default=600, help="number of random-character conversations")
    ap.add_argument("--model", default="claude-sonnet-5-5", help="Claude model that writes the data")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="train.jsonl")
    ap.add_argument("--seed-repeat", type=int, default=3, help="how many times the hand-written examples are repeated")
    ap.add_argument("--only", default="", help="only random characters whose personality matches this regex (e.g. \"경상도|사극\")")
    a = ap.parse_args()

    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key and (a.rina or a.general):
        sys.exit("ANTHROPIC_API_KEY가 없어. 환경 변수로 넣어줘.")

    rng = random.Random(a.seed)
    rina = json.loads((HERE / "characters" / "rina.json").read_text(encoding="utf-8"))["characters"][0]
    seeds = [json.loads(l) for l in (HERE / "seed_examples.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rina_seeds = [s for s in seeds if s["character"]["name"] == rina["name"]]
    other_seeds = [s for s in seeds if s["character"]["name"] != rina["name"]]

    jobs = []
    for _ in range(a.rina):
        jobs.append((rina, rng.choice(RINA_SCENES), rng.randint(2, 4), rina_seeds))
    for _ in range(a.general):
        c = random_character(rng)
        while a.only and not re.search(a.only, c["persona"]):
            c = random_character(rng)
        jobs.append((c, rng.choice(SCENES), rng.randint(2, 4), other_seeds))

    rows, dropped, tok_in, tok_out = [], {}, 0, 0
    def work(job):
        character, scene, turns, sd = job
        prompt = GEN_PROMPT.format(scene=scene, turns=turns, examples=example_block(sd, random.Random()),
                                   sheet=system_prompt(character))
        text, usage = call_claude(key, a.model, prompt)
        t = parse_turns(text)
        why = "bad json" if t is None else check(character, t)
        return character, t, why, usage

    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for n, f in enumerate(as_completed(futs), 1):
            character, t, why, usage = f.result()
            tok_in += usage.get("input_tokens", 0); tok_out += usage.get("output_tokens", 0)
            if why: dropped[why] = dropped.get(why, 0) + 1
            else: rows.append(to_sample(character, t))
            if n % 25 == 0 or n == len(jobs):
                print(f"{n}/{len(jobs)} 완료 · 쓸 수 있는 대화 {len(rows)}개 · 버림 {dropped} · 토큰 입력 {tok_in:,} / 출력 {tok_out:,}", flush=True)

    for s in seeds:                      # hand-written examples, repeated so they weigh more
        for _ in range(a.seed_repeat):
            rows.append(to_sample(s["character"], s["turns"]))
    rng.shuffle(rows)
    with open(a.out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\n{a.out}에 {len(rows)}개 저장했어.")

if __name__ == "__main__":
    main()
