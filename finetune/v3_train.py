"""
3차 학습을 Colab이 아닌 GPU 서버에서 돌리는 스크립트 (v3_train_colab.ipynb와 같은 학습).

준비 (NVIDIA GPU, CUDA가 있는 리눅스 서버):
    pip install unsloth
    export HF_TOKEN=hf_...            # Hugging Face에 올릴 때만 (Write 권한 토큰)

실행:
    python v3_train.py --data v3_train.jsonl --hf-repo 아이디/qwen4b-chat-v3-GGUF
    python v3_train.py --data v3_train.jsonl --gguf-dir out_gguf     # 올리지 않고 서버에 GGUF 파일로 저장

중간 저장: --ckpt 폴더(기본 ckpt_v3)에 50스텝마다 저장해. 끊기면 같은 명령을 다시 실행하면 이어서 해.
"""
import argparse, glob, json, os

BASE_CHOICES = {
    "qwen2b":  "huihui-ai/Huihui-Qwen3.5-2B-abliterated",
    "qwen4b":  "huihui-ai/Huihui-Qwen3.5-4B-abliterated",
    "gemma2b": "huihui-ai/Huihui-gemma-4-E2B-it-abliterated",
    "gemma4b": "huihui-ai/Huihui-gemma-4-E4B-it-abliterated",
    "kanana":  "kakaocorp/kanana-1.5-2.1b-instruct-2505",
}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="v3_train.jsonl", help="학습 파일 (한 줄에 {\"messages\": [...]})")
    ap.add_argument("--pick", default="qwen4b", choices=list(BASE_CHOICES))
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lora-r", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--batch", type=int, default=2, help="GPU 메모리가 크면 4~8로 올려도 돼")
    ap.add_argument("--grad-accum", type=int, default=4, help="batch × grad-accum = 한 스텝에 배우는 대화 수 (기본 8)")
    ap.add_argument("--ckpt", default="ckpt_v3", help="중간 저장 폴더")
    ap.add_argument("--save-steps", type=int, default=50)
    ap.add_argument("--hf-repo", default="", help="GGUF를 올릴 Hugging Face 저장소 (예: 아이디/qwen4b-chat-v3-GGUF)")
    ap.add_argument("--gguf-dir", default="", help="올리지 않고 GGUF를 저장할 서버 폴더")
    a = ap.parse_args()
    if not a.hf_repo and not a.gguf_dir:
        ap.error("--hf-repo 또는 --gguf-dir 중 하나는 정해줘")

    from unsloth import FastModel   # unsloth는 다른 것보다 먼저 불러와야 해
    from unsloth.chat_templates import train_on_responses_only
    from datasets import Dataset
    from trl import SFTTrainer, SFTConfig

    rows = [json.loads(l) for l in open(a.data, encoding="utf-8") if l.strip()]
    print("학습 대화:", len(rows), "개 / 바탕 모델:", BASE_CHOICES[a.pick])

    model, tokenizer = FastModel.from_pretrained(BASE_CHOICES[a.pick], max_seq_length=a.max_len, load_in_4bit=True)
    tok = getattr(tokenizer, "tokenizer", tokenizer)   # 사진 처리기가 붙어 있으면 글자용 토크나이저만
    model = FastModel.get_peft_model(
        model, finetune_vision_layers=False, finetune_language_layers=True,
        finetune_attention_modules=True, finetune_mlp_modules=True,
        r=a.lora_r, lora_alpha=a.lora_r, lora_dropout=0, bias="none", random_state=3407)

    # 사용자/캐릭터 구분 표시를 찾아서 캐릭터 답장만 배우게 해
    probe = tok.apply_chat_template(
        [{"role": "system", "content": "SYSX"}, {"role": "user", "content": "USRX"}, {"role": "assistant", "content": "ASTX"}], tokenize=False)
    if "<|im_start|>" in probe:
        inst, resp = "<|im_start|>user\n", "<|im_start|>assistant\n"
    elif "<|turn>" in probe:
        inst, resp = "<|turn>user\n", "<|turn>model\n"
    else:
        inst = probe[probe.index("SYSX") + 4: probe.index("USRX")]
        resp = probe[probe.index("USRX") + 4: probe.index("ASTX")]
    ds = Dataset.from_list(rows).map(
        lambda b: {"text": [tok.apply_chat_template(m, tokenize=False) for m in b["messages"]]},
        batched=True, remove_columns=["messages"])

    trainer = SFTTrainer(
        model=model, processing_class=tok, train_dataset=ds,
        args=SFTConfig(dataset_text_field="text", max_length=a.max_len,
            per_device_train_batch_size=a.batch, gradient_accumulation_steps=a.grad_accum,
            num_train_epochs=a.epochs, learning_rate=2e-4, warmup_ratio=0.05,
            lr_scheduler_type="linear", optim="adamw_8bit", weight_decay=0.01,
            logging_steps=10, seed=3407, output_dir=a.ckpt, report_to="none",
            save_strategy="steps", save_steps=a.save_steps, save_total_limit=2))
    trainer = train_on_responses_only(trainer, instruction_part=inst, response_part=resp)

    ex = trainer.train_dataset[0]
    learned = [t for t, l in zip(ex["input_ids"], ex["labels"]) if l != -100]
    print("배우는 부분 미리보기 (캐릭터 답장만 나와야 정상):\n", tok.decode(learned)[:300])

    saved = sorted(glob.glob(os.path.join(a.ckpt, "checkpoint-*")), key=lambda p: int(p.rsplit("-", 1)[1]))
    print("이어서 학습:" if saved else "처음부터 학습", saved[-1] if saved else "")
    trainer.train(resume_from_checkpoint=saved[-1] if saved else None)

    if a.gguf_dir:
        model.save_pretrained_gguf(a.gguf_dir, tokenizer, quantization_method="q4_k_m")
        print("GGUF 저장:", a.gguf_dir)
    if a.hf_repo:
        token = os.environ.get("HF_TOKEN")
        if not token:
            raise SystemExit("HF_TOKEN 환경 변수가 없어. 학습 결과는 " + a.ckpt + "에 남아 있어.")
        model.push_to_hub_gguf(a.hf_repo, tokenizer, quantization_method="q4_k_m", token=token, private=False)
        print("올라감: https://huggingface.co/" + a.hf_repo)

if __name__ == "__main__":
    main()
