# 3차 학습 결과 (v2.1)

- 바탕 모델: huihui-ai/Huihui-Qwen3.5-4B-abliterated (LoRA r=32)
- 데이터: `v3_train.jsonl` 3,350개 (기본 대화 952 + 손으로 쓴 캐릭터 대화 2,398)
- 2 epochs, 824 steps, 배치 2 × 누적 4, 최대 길이 2048
- 학습 시간 약 44분 (GPU 서버, `v3_train.py`)
- loss: 3.91(시작) → 약 2.1(1 epoch 끝) → 약 1.6(끝), 전체 평균 train_loss 2.03
- 결과물: `Huihui-Qwen3.5-4B-abliterated.Q4_K_M.gguf` (약 2.7GB)
  - GitHub 릴리스 파일 한 개 한도(2GB) 때문에 v2.1 릴리스에 두 조각(`.part1`, `.part2`)으로 올렸어.
  - 합치기: `cat Huihui-Qwen3.5-4B-abliterated.Q4_K_M.gguf.part1 Huihui-Qwen3.5-4B-abliterated.Q4_K_M.gguf.part2 > Huihui-Qwen3.5-4B-abliterated.Q4_K_M.gguf`
  - 사진 기능 파일(mmproj)은 글자 채팅에 안 써서 뺐어.

파일
- `loss.tsv`: 10스텝마다 loss
- `run.log`: 서버 실행 기록
