#!/usr/bin/env python  # -*- coding: utf-8 -*-
"""
dpo_finetune_gpt2_lora_ds.py
--------------------------------------------------
示例脚本：在 GPT‑2 上使用 **LoRA + DPO** 并通过 **DeepSpeed (ZeRO‑2)** 高效微调。
- LoRA: 低秩适配器，只训练极少量参数，显存友好；
- DeepSpeed: 支持多 GPU / 大模型高效并行与自动梯度裁剪、混合精度。

数据要求：`train.jsonl` 每行包含 {"prompt", "chosen", "rejected"}。
所有关键步骤都有中文注释，便于学习与二次开发。
"""

# -------- 标准库 --------
import json
from pathlib import Path
from dataclasses import dataclass
from typing import List, Dict
import os

# -------- 第三方库 --------
import torch
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
from tqdm import tqdm

from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    get_linear_schedule_with_warmup,
)

# LoRA (PEFT)
from peft import (
    get_peft_model,
    LoraConfig,
    TaskType,
)

# 设置 Hugging Face 缓存目录
os.environ["HF_HOME"] = "./thirdparty/huggingface_cache"
# 或者只设置 Transformers 的模型缓存目录
os.environ["TRANSFORMERS_CACHE"] = "./thirdparty/transformers_cache"

# ------------------------- 配置区域 -------------------------
@dataclass
class TrainConfig:
    model_name: str = "gpt2"                   # 基础模型
    train_file: str = "train.json"           # 训练数据路径
    output_dir: str = "dpo_gpt2_lora_ds"      # 输出目录
    num_epochs: int = 1                         # epoch 数
    batch_size: int = 1                         # 每张 GPU 的 micro‑batch 大小
    learning_rate: float = 5e-5                 # AdamW LR（DeepSpeed 内部会接管 AdamW）
    warmup_ratio: float = 0.1                   # 预热比例
    beta: float = 0.1                           # DPO 温度
    max_seq_len: int = 1024                     # 最大序列长度
    save_steps: int = 1000                      # DeepSpeed global step 保存频率
    lora_r: int = 8                             # LoRA rank
    lora_alpha: int = 32                        # LoRA α
    lora_dropout: float = 0.05                  # LoRA dropout

config = TrainConfig()
Path(config.output_dir).mkdir(parents=True, exist_ok=True)

# ------------------------- DeepSpeed 配置 -------------------------
# 这里用 ZeRO‑2 & FP16；根据显卡数量和显存可自行调整 stage / offload。
ds_config = {
    "train_micro_batch_size_per_gpu": config.batch_size,
    "gradient_accumulation_steps": 1,
    "fp16": {"enabled": True},
    "zero_optimization": {
        "stage": 2,
        "contiguous_gradients": True,
        "overlap_comm": True,
        "reduce_scatter": True,
    },
    "gradient_clipping": 1.0,
    "steps_per_print": 100,
    "wall_clock_breakdown": False,
}

# ------------------------- 设备与 tokenizer -------------------------
# DeepSpeed 会封装 DataParallel，device 在 engine 内部管理；这里仍留一个 local device 方便手动张量操作。
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

tokenizer = AutoTokenizer.from_pretrained(config.model_name)
# GPT‑2 无 PAD token，使用 EOS 作为 padding
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token

# ------------------------- 数据相关 Helper -------------------------

def encode(prompt: str, response: str):
    """将 prompt+response 编码为张量，并返回 prompt token 长度。"""
    combined = prompt + response
    encoded = tokenizer(
        combined,
        truncation=True,
        max_length=config.max_seq_len,
        return_tensors="pt",
    )
    prompt_len = len(
        tokenizer(prompt, truncation=True, max_length=config.max_seq_len)["input_ids"]
    )
    return encoded["input_ids"], encoded["attention_mask"], prompt_len


def get_log_probs(input_ids: torch.Tensor, attention_mask: torch.Tensor, response_start: torch.Tensor, model):
    """计算 response 段落总体 log‑prob（保留计算图用于反向）。"""
    outputs = model(input_ids, attention_mask=attention_mask)
    logits = outputs.logits[:, :-1, :]                 # [B, T‑1, V]
    labels = input_ids[:, 1:]
    log_probs = F.log_softmax(logits, dim=-1)
    selected = log_probs.gather(2, labels.unsqueeze(-1)).squeeze(-1)  # [B, T‑1]
    resp_lp = []
    for row, start in zip(selected, response_start):
        resp_lp.append(row[start.item() - 1 :].sum())
    return torch.stack(resp_lp)                        # [B]

# ------------------------- 数据集 & DataLoader -------------------------
class PreferenceDataset(Dataset):
    def __init__(self, path: str):
        self.samples: List[Dict[str, str]] = [json.loads(l) for l in open(path, "r", encoding="utf‑8")]
    def __len__(self):
        return len(self.samples)
    def __getitem__(self, idx):
        return self.samples[idx]

def collate_fn(batch: List[Dict[str, str]]):
    prompts, chosens, rejecteds = [], [], []
    for s in batch:
        prompts.append(s["prompt"])
        chosens.append(s["chosen"])
        rejecteds.append(s["rejected"])

    # 批量编码 + padding 一步完成
    chosen_enc = tokenizer(
        [p + c for p, c in zip(prompts, chosens)],
        padding=True,
        truncation=True,
        max_length=config.max_seq_len,
        return_tensors="pt",
    )
    rejected_enc = tokenizer(
        [p + r for p, r in zip(prompts, rejecteds)],
        padding=True,
        truncation=True,
        max_length=config.max_seq_len,
        return_tensors="pt",
    )
    # prompt token 长度（一样）
    prompt_lens = torch.tensor([len(tokenizer(p)["input_ids"]) for p in prompts])
    return (
        chosen_enc["input_ids"],
        chosen_enc["attention_mask"],
        prompt_lens,
        rejected_enc["input_ids"],
        rejected_enc["attention_mask"],
        prompt_lens,  # prompt 长度对 chosen/rejected 相同
    )

train_loader = DataLoader(
    PreferenceDataset(config.train_file),
    batch_size=config.batch_size,
    shuffle=True,
    collate_fn=collate_fn,
    drop_last=True,
)

# ------------------------- 模型 + LoRA -------------------------
base_model = AutoModelForCausalLM.from_pretrained(config.model_name)

lora_cfg = LoraConfig(
    r=config.lora_r,
    lora_alpha=config.lora_alpha,
    target_modules=["c_attn", "q_proj", "v_proj"],   # GPT‑2 常用注入点，按需调整
    lora_dropout=config.lora_dropout,
    bias="none",
    task_type=TaskType.CAUSAL_LM,
)
model_lora = get_peft_model(base_model, lora_cfg)

# ------------------------- DeepSpeed 初始化 -------------------------
# DeepSpeed 接管优化器与学习率调度；我们只需把 lr 传进去。
parameters = filter(lambda p: p.requires_grad, model_lora.parameters())
model_engine, optimizer, _, scheduler = deepspeed.initialize(
    model=model_lora,
    model_parameters=parameters,
    config=ds_config,
)

# 方便后续 get_log_probs 调用
def forward_model(*args, **kwargs):
    return model_engine(*args, **kwargs)

# ------------------------- 训练循环 -------------------------
step_global = 0
for epoch in range(config.num_epochs):
    pbar = tqdm(train_loader, desc=f"Epoch {epoch+1}")
    for batch in pbar:
        (
            chosen_ids,
            chosen_masks,
            chosen_plens,
            rejected_ids,
            rejected_masks,
            rejected_plens,
        ) = batch
        # 把数据移动到当前 DeepSpeed 设备 (model_engine.device)
        chosen_ids = chosen_ids.to(model_engine.device)
        chosen_masks = chosen_masks.to(model_engine.device)
        rejected_ids = rejected_ids.to(model_engine.device)
        rejected_masks = rejected_masks.to(model_engine.device)
        chosen_plens = chosen_plens.to(model_engine.device)
        rejected_plens = rejected_plens.to(model_engine.device)

        # 计算 log‑prob
        chosen_lp = get_log_probs(chosen_ids, chosen_masks, chosen_plens, forward_model)
        rejected_lp = get_log_probs(rejected_ids, rejected_masks, rejected_plens, forward_model)

        # DPO 损失
        loss = -F.logsigmoid(config.beta * (chosen_lp - rejected_lp)).mean()

        # 反向传播 & 参数更新 — DeepSpeed API
        model_engine.backward(loss)
        model_engine.step()

        # 记录
        if step_global % 50 == 0:
            pbar.set_postfix({"loss": loss.item()})

        # 保存检查点（仅保存 LoRA adapter 权重，文件体积更小）
        if step_global % config.save_steps == 0 and step_global > 0 and model_engine.global_rank == 0:
            ckpt_path = Path(config.output_dir) / f"checkpoint-{step_global}"
            ckpt_path.mkdir(parents=True, exist_ok=True)
            model_engine.module.save_pretrained(ckpt_path)
            tokenizer.save_pretrained(ckpt_path)

        step_global += 1

# ------------------------- 训练完成：保存最终 LoRA 适配器 -------------------------
if model_engine.global_rank == 0:
    model_engine.module.save_pretrained(config.output_dir)
    tokenizer.save_pretrained(config.output_dir)
    print("训练完成，LoRA 适配器已保存到", config.output_dir)
