"""dpo_finetune.py
使用 Direct Preference Optimization (DPO) 微调 GPT-2。
代码适用于 HuggingFace Transformers，数据格式为 JSONL，每行包含 prompt / chosen / rejected。
每一行代码都带中文注释，方便学习和修改。
"""

import json  # 标准库：解析 JSON 数据
import math  # 标准库：用于数学运算（例如计算总步数）
from pathlib import Path  # 标准库：处理文件路径
from dataclasses import dataclass  # 标准库：快捷定义配置数据类
from typing import List, Dict  # 标准库：类型提示
import os

import torch  # PyTorch 主库
import torch.nn.functional as F  # PyTorch 的函数式 API
from torch.utils.data import Dataset, DataLoader  # PyTorch 数据加载工具
from torch.optim import AdamW
from transformers import (  # HuggingFace Transformer 组件
    AutoTokenizer,  # 分词器加载器
    AutoModelForCausalLM,  # 自回归语言模型加载器
    get_linear_schedule_with_warmup  # 线性学习率预热调度器
)
from tqdm import tqdm  # 进度条显示库
from peft import get_peft_model, LoraConfig, TaskType

# 设置 Hugging Face 缓存目录
os.environ["HF_HOME"] = "./thirdparty/huggingface_cache"
# 或者只设置 Transformers 的模型缓存目录
os.environ["TRANSFORMERS_CACHE"] = "./thirdparty/transformers_cache"
local_dir = "./thirdparty/huggingface_cache/tinyllama1.1B"

# ------------------------- 配置区域 -------------------------
@dataclass  # 使用数据类简化配置管理
class TrainConfig:
    model_name: str = "TinyLlama/TinyLlama-1.1B-Chat-v1.0"  # 基础模型名称或本地路径
    train_file: str = "./T_json/DPOtrain.json"  # 训练数据文件
    output_dir: str = "dpo_tinyllama1.1B_finetuned"  # 微调后模型保存路径
    num_epochs: int = 20  # 训练 epoch 数
    batch_size: int = 1  # 单卡批大小（示例用小 batch）
    learning_rate: float = 5e-5  # 初始学习率
    warmup_ratio: float = 0.1  # 预热步数比例
    beta: float = 0.1  # DPO 温度超参
    max_seq_len: int = 2048  # 最大序列长度（GPT-2 支持到 1024）
    save_steps: int = 500  # 每隔多少步保存模型
    logging_steps: int = 50  # 每隔多少步打印日志
    gradient_clip_val: float = 1.0  # 梯度裁剪阈值（防止梯度爆炸）
    lora_r: int = 64                             # LoRA rank
    lora_alpha: int = 128                        # LoRA α
    lora_dropout: float = 0.05                  # LoRA dropout


config = TrainConfig()  # 实例化配置
Path(config.output_dir).mkdir(parents=True, exist_ok=True)  # 如果输出目录不存在则创建

# ------------------------- 初始化设备 -------------------------
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")  # 根据硬件情况选择 GPU 或 CPU

# ------------------------- 加载 模型 -------------------------
# ------------------------- 加载 tokenizer -------------------------
tokenizer = AutoTokenizer.from_pretrained(local_dir)  # 载入基础模型同款分词器
model = AutoModelForCausalLM.from_pretrained(local_dir).to(device)
tokenizer.pad_token = tokenizer.eos_token  # GPT-2 没有官方 PAD；用 EOS 代替
model.resize_token_embeddings(len(tokenizer))  # 如果使用了新的 tokenizer，需要调整 embedding 尺寸

# tokenizer = AutoTokenizer.from_pretrained(config.model_name)  # 载入基础模型同款分词器
# model = AutoModelForCausalLM.from_pretrained(config.model_name).to(device)

# model.save_pretrained(local_dir)
# tokenizer.save_pretrained(local_dir)

# ------------------------- 编码辅助函数 -------------------------
def encode(prompt: str, response: str):  # 定义函数：编码 prompt+response，并返回 prompt 长度
    full_text = prompt + response  # 将 prompt 与 response 拼接为完整输入
    tokenized = tokenizer(  # 调用 tokenizer 编码
        full_text,
        truncation=True,  # 如超过最大长度则截断
        max_length=config.max_seq_len,  # 最长长度
        return_tensors="pt"  # 返回 PyTorch 张量
    )
    input_ids = tokenized["input_ids"]  # 获取 token ID 序列
    attention_mask = tokenized["attention_mask"]  # 获取 attention mask
    prompt_len = len(  # 计算 prompt 所占 token 数
        tokenizer(prompt, truncation=True, max_length=config.max_seq_len)["input_ids"]
    )
    return input_ids, attention_mask, prompt_len  # 返回编码结果与 prompt 长度

# ------------------------- 计算 log-prob 辅助函数 -------------------------

def get_log_probs(input_ids: torch.Tensor, attention_mask: torch.Tensor, response_start: int):  # 定义函数：计算 response 部分 log-prob
    # with torch.no_grad():  # 关闭梯度记录（仅前向推理）
    #     outputs = model(  # 调用模型前向传播
    #         input_ids.to(device),  # 将输入搬到设备
    #         attention_mask=attention_mask.to(device)  # 同步搬设备
    #     )
    outputs = model(input_ids.to(device), attention_mask=attention_mask.to(device))
    logits = outputs.logits[:, :-1, :]  # 去掉最后一个时间步的 logits
    labels = input_ids[:, 1:].to(device)  # 标签是下一个 token 的 ID
    log_probs = F.log_softmax(logits, dim=-1)  # 对词表维度取 softmax 并加 log 得到 log-prob
    selected_log_probs = log_probs.gather(  # 取出每步预测到正确 token 的 log-prob
        2,  # 在词表维度收集
        labels.unsqueeze(-1)  # 扩展维度以便 gather
    ).squeeze(-1)  # 压缩末尾维度
    response_log_probs = selected_log_probs[:, response_start - 1:]  # 仅保留 response 部分（注意对齐 -1）
    return response_log_probs.sum(dim=1)  # 求和得到 response 总 log-prob

# ------------------------- 自定义数据集 -------------------------


class PreferenceDataset(Dataset):  # 继承 PyTorch Dataset
    """读取 JSONL 文件，每行格式：{"prompt": "...", "chosen": "...", "rejected": "..."}"""
    def __init__(self, path: str):  # 构造函数：传入数据文件路径
        self.samples: List[Dict[str, str]] = []  # 用列表存储样本
        with open(path, "r", encoding="utf-8") as f:  # 打开文件
            for line in f:  # 逐行读取
                self.samples.append(json.loads(line))  # 解析 JSON 并存入列表

    def __len__(self):  # 返回样本数量
        return len(self.samples)

    def __getitem__(self, idx):  # 根据索引获取样本
        return self.samples[idx]  # 直接返回字典

# ------------------------- collate 函数 -------------------------

def collate_fn(batch: List[Dict[str, str]]):  # 定义批处理函数，将列表样本组合成张量 batch
    chosen_inputs, chosen_masks, chosen_prompt_lens = [], [], []  # 初始化容器
    rejected_inputs, rejected_masks, rejected_prompt_lens = [], [], []  # 同上，处理 rejected
    for sample in batch:  # 遍历一个 mini-batch
        ci, cm, cpl = encode(sample["prompt"], sample["chosen"])  # 对 chosen 编码
        ri, rm, rpl = encode(sample["prompt"], sample["rejected"])  # 对 rejected 编码
        chosen_inputs.append(ci)  # 收集编码结果
        chosen_masks.append(cm)
        chosen_prompt_lens.append(cpl)
        rejected_inputs.append(ri)
        rejected_masks.append(rm)
        rejected_prompt_lens.append(rpl)
    # 将列表拼接为批张量；维度 = [batch_size, seq_len]
    batch_chosen_ids = torch.cat(chosen_inputs, dim=0)
    batch_chosen_masks = torch.cat(chosen_masks, dim=0)
    batch_rejected_ids = torch.cat(rejected_inputs, dim=0)
    batch_rejected_masks = torch.cat(rejected_masks, dim=0)
    # prompt_len 列表转张量，方便后续切片
    batch_chosen_plens = torch.tensor(chosen_prompt_lens)
    batch_rejected_plens = torch.tensor(rejected_prompt_lens)
    return (  # 返回一个元组，后续直接解包
        batch_chosen_ids,
        batch_chosen_masks,
        batch_chosen_plens,
        batch_rejected_ids,
        batch_rejected_masks,
        batch_rejected_plens
    )

# ------------------------- 初始化数据集和 DataLoader -------------------------

train_dataset = PreferenceDataset(config.train_file)  # 构建数据集实例
train_loader = DataLoader(  # 构建 DataLoader
    train_dataset,
    batch_size=config.batch_size,
    shuffle=True,
    collate_fn=collate_fn,
    drop_last=True
)

lora_cfg = LoraConfig(
    r=config.lora_r,
    lora_alpha=config.lora_alpha,
    target_modules=["c_attn", "q_proj", "v_proj"],   # GPT‑2 常用注入点，按需调整
    lora_dropout=config.lora_dropout,
    bias="none",
    task_type=TaskType.CAUSAL_LM,
)
model_lora = get_peft_model(model, lora_cfg)


# ------------------------- 初始化优化器和学习率调度器 -------------------------

optimizer = AdamW(model.parameters(), lr=config.learning_rate)
total_steps = len(train_loader) * config.num_epochs
warmup_steps = int(config.warmup_ratio * total_steps)
scheduler = get_linear_schedule_with_warmup(optimizer, warmup_steps, total_steps)

# ------------------------- 开始训练 -------------------------

step = 0
model.train()
for epoch in range(config.num_epochs):
    pbar = tqdm(train_loader, desc=f"Epoch {epoch + 1}")
    for batch in pbar:
        (
            chosen_ids,
            chosen_masks,
            chosen_plens,
            rejected_ids,
            rejected_masks,
            rejected_plens,
        ) = batch

        # 计算 log-probs
        chosen_logps = get_log_probs(chosen_ids, chosen_masks, chosen_plens)
        rejected_logps = get_log_probs(rejected_ids, rejected_masks, rejected_plens)

        # DPO 损失函数：logsigmoid(beta * (chosen - rejected))
        loss = -F.logsigmoid(config.beta * (chosen_logps - rejected_logps)).mean()

        # 反向传播与优化步骤
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), config.gradient_clip_val)
        optimizer.step()
        scheduler.step()

        # 日志记录
        if step % config.logging_steps == 0:
            pbar.set_postfix({"loss": loss.item()})

        # 模型保存
        if step % config.save_steps == 0 and step > 0:
            model.save_pretrained(f"{config.output_dir}/checkpoint-{step}")
            tokenizer.save_pretrained(f"{config.output_dir}/checkpoint-{step}")

        step += 1

# 最终模型保存
model.save_pretrained(config.output_dir)
tokenizer.save_pretrained(config.output_dir)
print("\n训练完成，模型已保存。")




