# 4차 학습 결과 (v2.2)

- 바탕 모델: huihui-ai/Huihui-Qwen3.5-4B-abliterated (LoRA r=32)
- 데이터: `v4_train.jsonl` 6,350개 (기본 대화 952 + 캐릭터 8명 손으로 쓴 대화 2,398 + 아무 설정 캐릭터 대화 3,000)
  - 만드는 법: `cp data/train_base.jsonl v4_train.jsonl && python add_handmade.py --out v4_train.jsonl` (sha256 608b1fa19dd93a06…)
- 2 epochs, 1,518 steps, 최대 길이 2048
  - unsloth가 대화를 이어 붙여(packing) 6,350개 → 3,795줄로 만들고, 배치 5 × 누적 1로 돌렸어 (한 스텝에 대화 약 8.4개).
- GPU 서버 (NVIDIA H200), 학습 시간 약 52분 (`v4_train.py`, 처음부터 학습)
- loss: 4.07(시작) → 약 2.25(1 epoch 끝) → 약 1.66(끝 10번 평균), 전체 평균 train_loss 2.108
- 결과물: `qwen4b_v4.Q4_K_M.gguf` (약 2.7GB)
  - Hugging Face: https://huggingface.co/eunso/qwen4b-v4-chat-GGUF (사이트 목록의 **v2.2 chat**)
  - GitHub 릴리스 v2.2에는 2GB 한도 때문에 두 조각으로 올렸어. 합치기: `cat qwen4b_v4.Q4_K_M.gguf.part1 qwen4b_v4.Q4_K_M.gguf.part2 > qwen4b_v4.Q4_K_M.gguf`
  - 학습된 LoRA 원본은 릴리스의 `lora_v4_final.zip`.
  - 사진 기능 파일(mmproj)은 글자 채팅에 안 써서 뺐어.

파일
- `loss.tsv`: 10스텝마다 loss
- `run.log`: 서버 실행 기록 (진행 막대 줄은 뺐어)
