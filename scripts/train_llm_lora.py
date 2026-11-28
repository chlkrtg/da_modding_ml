"""Автономный скрипт QLoRA-дообучения Qwen2.5-3B-Instruct под NVIDIA RTX 4060 (8 ГБ VRAM)."""

from __future__ import annotations

import argparse
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig, PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from trl import SFTConfig, SFTTrainer

BASE_MODEL_ID = "Qwen/Qwen2.5-3B-Instruct"


def train_lora(
    dataset_path: Path,
    output_dir: Path,
    epochs: int = 3,
    merge_weights: bool = True,
) -> None:
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU не обнаружена! Запустите скрипт на ПК с NVIDIA RTX 4060.")

    print(
        f"GPU: {torch.cuda.get_device_name(0)} | "
        f"VRAM: {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} ГБ"
    )

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL_ID, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL_ID,
        quantization_config=bnb_config,
        device_map="auto",
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
    )

    lora_config = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
    )

    dataset = load_dataset("json", data_files=str(dataset_path), split="train")

    def format_chat(example: dict[str, str]) -> dict[str, str]:
        text = tokenizer.apply_chat_template(
            example["messages"],
            tokenize=False,
            add_generation_prompt=False,
        )
        return {"text": text}

    formatted_dataset = dataset.map(format_chat, remove_columns=dataset.column_names)

    adapter_dir = output_dir / "lora_adapter"
    training_args = SFTConfig(
        output_dir=str(adapter_dir),
        num_train_epochs=epochs,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=4,
        learning_rate=2e-4,
        lr_scheduler_type="cosine",
        warmup_ratio=0.05,
        logging_steps=10,
        save_strategy="epoch",
        bf16=True,
        gradient_checkpointing=True,
        max_seq_length=768,
        dataset_text_field="text",
        optim="paged_adamw_8bit",
        report_to="none",
    )

    trainer = SFTTrainer(
        model=model,
        args=training_args,
        train_dataset=formatted_dataset,
        peft_config=lora_config,
        processing_class=tokenizer,
    )

    trainer.train()
    trainer.model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    print(f"LoRA-адаптер сохранён в: {adapter_dir}")

    if merge_weights:
        print("Объединение LoRA-адаптера с базовой моделью в FP16...")
        del trainer, model
        torch.cuda.empty_cache()

        base_fp16 = AutoModelForCausalLM.from_pretrained(
            BASE_MODEL_ID,
            torch_dtype=torch.float16,
            device_map="cpu",
            trust_remote_code=True,
        )
        merged_model = PeftModel.from_pretrained(base_fp16, str(adapter_dir)).merge_and_unload()
        merged_dir = output_dir / "merged_archivist_da2"
        merged_model.save_pretrained(str(merged_dir), safe_serialization=True)
        tokenizer.save_pretrained(str(merged_dir))
        print(f"Готовая модель сохранена в: {merged_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="QLoRA fine-tuning for DA2 Archivist LLM")
    parser.add_argument("--dataset", type=Path, default=Path("llm_train_dataset.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("archivist_output"))
    parser.add_argument("--epochs", type=int, default=3)
    args = parser.parse_args()
    train_lora(dataset_path=args.dataset, output_dir=args.out, epochs=args.epochs)
