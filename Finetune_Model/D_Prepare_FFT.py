import os
import pdfplumber
import nltk
from nltk.tokenize import sent_tokenize
import psycopg2

import openai
from openai import OpenAI
import time

import json
import datetime

# Fetch variables
USER="postgres.wvsidrvvnomfpmfuekkz" 
PASSWORD="HxEduSys"
HOST="aws-0-ap-northeast-1.pooler.supabase.com"
PORT="5432"
DBNAME="postgres"

# Connect to the database
try:
    connection = psycopg2.connect(
        user=USER,
        password=PASSWORD,
        host=HOST,
        port=PORT,
        dbname=DBNAME
    )   
    # Create a cursor to execute SQL queries
    cursor = connection.cursor()
    
    # Example query
    cursor.execute('''SELECT "Key" FROM "HxKey" WHERE "id" = '1';;''')
    rows = cursor.fetchall()

    OpenAIKey = rows[0][0]
    
    cursor.execute('''SELECT "Key" FROM "HxKey" WHERE "id" = '2';;''')
    rows = cursor.fetchall()
    Model_Name = rows[0][0]
    # Close the cursor and connection
    cursor.close()
    connection.close()
except Exception as e:
    print(f"Failed to connect: {e}")
   
os.environ["OPENAI_API_KEY"] = OpenAIKey
MODEL = Model_Name


def run_prompt(prompt_style, prompt_task, temperature = 0):
    OPENAI_RATE_LIMIT = 0.6
    
    client = OpenAI()
    start_time = time.perf_counter()
    try:
        chat_completion = client.chat.completions.create(
        model = MODEL,
        messages = [{"role": "system", "content": prompt_style}, 
                    {"role": "user", "content": prompt_task}],
        temperature = temperature,
        # seed = 42,
        )
        response = chat_completion.choices[0].message
    except openai.OpenAIError as e:
        response = f"ERROR: {e}"
    finally:
        end_time = time.perf_counter()
    if end_time - start_time < OPENAI_RATE_LIMIT:
        time.sleep(OPENAI_RATE_LIMIT - (end_time - start_time))
    return response

# 第一次运行需要取消下面注释以下载分句模型：
# nltk.download('punkt', download_dir='./thirdparty/nltk_cache')
nltk.data.path.append('./thirdparty/nltk_cache')

# -------- PDF 路径 ------------
PDF_DIR = "./PDFFile/"
pdf_file = next((f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")), None)
if not pdf_file:
    raise FileNotFoundError("PDFFile/ 目录下找不到 PDF！")
pdf_path = os.path.join(PDF_DIR, pdf_file)

# -------- 提取句子 ------------
sentences = []
correct_sentence = []
with pdfplumber.open(pdf_path) as pdf:
    for page in pdf.pages:
        text = page.extract_text()
        if text:
            clean_text = text.strip().replace('\n', ' ')
            # 使用 nltk 分句
            clean_text = ' '.join(clean_text.split())
            sents = sent_tokenize(clean_text)
            sentences.extend(sents)
for i in sentences:
    prompt_translate_system ="""
            You are an assistant tasked with sentence checking.
            Context only in English.
            """
    prompt_translate_user = f"""
            Check whether the context is one sentence with some errors that words are not being splited.
            If yes, please return the sentence with correct splited words without any additional information.
            If no, return 0
            Only give me the return, do not start with "Here is the return" or anything like that.
            Context: {i}
            """
    C_sentence = run_prompt(prompt_translate_system, prompt_translate_user).content
    correct_sentence.append(C_sentence)

Prompt_Data = []
Accept_Data = []
Reject_Data = []
for i in correct_sentence:
    prompt_translate_system ="""
            You are an assistant tasked with sentence polishing.
            Context only in English.
            """
    prompt_translate_user_1 = f"""
            Rewrite the sentence must keep the original meaning, and must not add any other external informations.
            You can change the sentence tones, structures and replace the words within other similar words.
            Rewrite it into the following style:
            Style: Low academic tone.
            Only give me the answer, do not start with "Here is the sentence" or anything like that.
            Sentence: {i}
            """
    prompt_translate_user_2 = f"""
            Rewrite the sentence must keep the original meaning, and must not add any other external informations.
            You can change the sentence tones, structures and replace the words within other similar words.
            Rewrite it into the following style:
            Style: Normal academic tone.
            Only give me the answer, do not start with "Here is the sentence" or anything like that.
            Sentence: {i}
            """
    P_sentence = run_prompt(prompt_translate_system, prompt_translate_user_1).content
    Rejected_sentence = run_prompt(prompt_translate_system, prompt_translate_user_2).content
    P_Train = f"Please polish this sentence with an academic tone. {P_sentence}"
    Prompt_Data.append(P_Train)
    Accept_Data.append(i)
    Reject_Data.append(Rejected_sentence)
    
dir_path = "./T_json"
os.makedirs(dir_path, exist_ok=True)

file_path = os.path.join(dir_path, "DPOtrain.json")

if os.path.exists(file_path):
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(dir_path, f"DPOtrain_{timestamp}.json")
    os.rename(file_path, backup_path)

with open(file_path, "w", encoding="utf-8") as f:
    for prompt, chosen, rejected in zip(Prompt_Data, Accept_Data, Reject_Data):
        record = {
            "prompt": prompt,
            "chosen": chosen,
            "rejected": rejected
        }
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
 
print(1)
    