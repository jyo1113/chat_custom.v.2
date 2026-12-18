# 캐릭터 말투 파인튜닝

작은 모델(abliterated 등)에 캐릭터 채팅 말투를 가르쳐서, 캐릭터 메신저에서 바로 쓸 수 있는 GGUF 파일로 만든다.

가르치는 것:
- 캐릭터 시트에 적힌 말투(존댓말/반말, 호칭, 사투리·사극 말투 등)를 끝까지 지키기
- 질문을 되묻지 않고 먼저 대답하기, 부탁받은 이야기·농담·추천은 바로 하기
- 비서 말투("도와드리겠습니다") 안 쓰기, 짧은 말풍선 여러 개로 나눠 말하기
- 손글씨 대화가 있는 캐릭터(리나, 키르아, 치아키, 태오, 미경)의 말투

학습 데이터는 일상 대화로만 만든다.

## 파일
| 파일 | 내용 |
|---|---|
| `train_colab.ipynb` | Colab에서 위부터 실행하면 데이터 준비 → 학습 → GGUF 변환 → Hugging Face 업로드까지 한다 |
| `data/train_base.jsonl` | 미리 만들어 둔 랜덤 캐릭터 대화 955개 (사투리·사극 포함). 노트북이 자동으로 써서 Claude 비용이 안 든다 |
| `handmade/*.jsonl` | 캐릭터별 손글씨 대화 (리나 200, 키르아 200, 치아키 200, 태오, 미경). 파일 이름 앞부분이 캐릭터 |
| `characters/*.json` | 캐릭터 파일. 메신저에서 "파일에서 가져오기"로 넣으면 학습 때와 똑같은 설정이 된다 |
| `add_handmade.py` | 손글씨 대화를 train.jsonl에 붙인다 (API 키 필요 없음). 말투가 틀린 대화는 걸러낸다 |
| `make_data.py` | Claude(API 키)로 랜덤 캐릭터 대화를 새로 만든다. 저장된 데이터 대신 새로 만들 때만 쓴다 |
| `seed_examples.jsonl` | 직접 쓴 예시 대화 14개. 데이터 만들 때 본보기로 쓰고, 학습에도 3번씩 들어가 있다 |

## 순서
1. https://colab.research.google.com 에서 "GitHub" 탭을 골라 `jyo1113/chat_custom.v.2`를 검색하고 `finetune/train_colab.ipynb`를 연다.
2. 런타임 유형을 **T4 GPU**로 바꾼다.
3. 보안 비밀에 `HF_TOKEN`(Write 권한)을 넣는다. 데이터를 새로 만들 때만 `ANTHROPIC_API_KEY`도 넣는다.
4. 설정 셀에서 `PICK`(바탕 모델)과 `HF_ID`(Hugging Face 아이디)를 바꾼다.
5. 위에서부터 차례로 실행한다. "학습 부분 확인" 셀에 캐릭터 답장만 나오는지 보고 학습을 시작한다.
6. 마지막 셀에 나온 링크를 메신저의 **모델 → 내 모델 추가**에 붙여넣는다.

## 바탕 모델 (`PICK`)
| 이름 | 모델 | 메모 |
|---|---|---|
| `qwen2b` | Qwen3.5 2B abliterated | 가벼움 |
| `qwen4b` | Qwen3.5 4B abliterated | 더 똑똑함, 사이트에서는 느림 |
| `gemma2b` | Gemma 4 E2B abliterated | 한국어가 자연스러움 |
| `gemma4b` | Gemma 4 E4B abliterated | 무거움 |
| `kanana` | Kanana 1.5 2.1B (abliterated 아님) | 한국어가 가장 자연스러움 |

## 손글씨 대화 추가하기
`handmade/<캐릭터>_<아무거나>.jsonl`에 한 줄에 대화 하나씩 `{"turns": [{"role": "user", ...}, {"role": "assistant", ...}]}`로 넣고, `add_handmade.py`의 `CHARACTERS`에 캐릭터 파일을 적는다. `python add_handmade.py --check`로 말투 검사를 할 수 있다.
태오·미경처럼 `RENAME`에 적힌 캐릭터는 대화마다 이름이 바뀌어 들어가서, 메신저에서 이름을 바꿔도 잘 따라간다.

## 5차 데이터 (7,150개)
`cp data/train_base.jsonl v5_train.jsonl && python add_handmade.py --out v5_train.jsonl` (sha256 828fb7e6dabe3990…)

v2.2를 써 보면서 나온 문제를 고치려고 만들었다.
- 새 손글씨 대화 800개 (`"at"`이 있는 줄): 리나 100, 다른 캐릭터 7명 140, 아무 설정 캐릭터 560명 560개. 시제, 일정, 끼니, 밥 사주기, 되물음, 연달아 온 톡, 고민, 추천, 설명, 농담, 화해, 정정 등.
- 사이트가 보내는 시각 안내를 학습 때도 똑같이 넣는다 (`now_line.py`, index.html의 `nowLine()`과 같아야 함). 시간 얘기가 없는 예전 대화 730개에도 넣는다.
- 리나짱 보드 이모티콘을 240여 종에서 쉬운 모양 13개로 통일했다 (`simple_faces.py`). 거의 한 번씩만 나와서 모델이 모양을 섞어 깨뜨렸다.
- 학습: `v5_train.py` (4차와 같은 설정).
- 짧게: `python quick_data.py v5_train.jsonl v5_quick.jsonl`로 뽑은 2,000개만 v2.2 LoRA에 이어서 한 번 배운다 (`v5_train.py --init-lora`).

## 6차 데이터 (7,690개, v2.4)
`cp data/train_base.jsonl v6_train.jsonl && python add_handmade.py --out v6_train.jsonl` (sha256 f8fc75b53775989a…)

v2.3을 써 보면서 나온 문제를 고치려고 새 손글씨 대화 540개를 더했다. 모두 `"at"`(시각 안내)이 있다.
- 나츠키 스바루 160개 (`characters/subaru.json`, 짧은 설정): 원작 사실, 에밀리아땅, 렘, 사망귀환 숨기기, 모르는 이름은 모른다고 하기, 약속, 연달아 온 질문.
- 모르간 80개 (`characters/morgan.json`): 상대는 남편, 여왕의 반말, 약속, 실수 짚어주기.
- 리나 40, 치아키 30, 다른 6명 30: 약속 시간·장소를 바꾸지 않기, 누가 어디로 가는지, 내 일정과 상대 일정 구분, 주말에 학교 없음, 사용자가 날을 잘못 말하면 짚어주기.
- 야간·주말 근무 캐릭터 100개 (`generic_i2`): 시각에 맞게 지금 하는 일 말하기, 근무 끝나는 시간은 설정대로.
- 연달아 온 질문·지어내지 않기·판타지 세계 100개 (`generic_i3`).
- 학습: `v6_train.py` (5차와 같은 설정).

## 시간
- 학습: Colab 무료 T4로 30분~1시간.
- 결과 파일: 2B 모델 기준 약 1.3~1.5GB (Q4_K_M).

## 라이선스
바탕 모델마다 원본 모델의 라이선스를 따른다. 리나, 키르아, 치아키는 실제 작품의 캐릭터라서, 만든 모델은 개인적으로만 쓰는 게 좋다.
