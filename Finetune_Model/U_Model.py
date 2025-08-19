from peft import PeftModel
from transformers import AutoTokenizer, AutoModelForCausalLM

local_dir = "./thirdparty/huggingface_cache/tinyllama1.1B"
finetuned_dir = "./dpo_tinyllama1.1B_finetuned"

base = AutoModelForCausalLM.from_pretrained(finetuned_dir)
# model = PeftModel.from_pretrained(base, finetuned_dir)
tokenizer = AutoTokenizer.from_pretrained(finetuned_dir)
tokenizer.pad_token = tokenizer.eos_token

prompt = "Please polish this sentence with an academic tone. This is important because it shows the character's traits, like their job, age, and personality."
inputs = tokenizer(prompt, return_tensors="pt")
outputs = base.generate(**inputs, max_new_tokens=1024)
print(tokenizer.decode(outputs[0], skip_special_tokens=True))
print(1)