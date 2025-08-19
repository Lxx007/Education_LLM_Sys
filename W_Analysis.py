from winreg import QueryInfoKey
import requests
from bs4 import BeautifulSoup
import openai
import time
from datetime import datetime
import os
from pathlib import Path
import shutil
from duckduckgo_search import DDGS
from sklearn.ensemble import IsolationForest
import base64
import pdfplumber
import fitz
import requests
import re

import openai
from openai import OpenAI
from langchain_community.embeddings import OpenAIEmbeddings
import psycopg2
import numpy as np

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
    cursor.execute('''SELECT "Key" FROM "HxKey" WHERE "id" = '3';;''')
    rows = cursor.fetchall()
    Brave_Key = rows[0][0]
    
    cursor.execute('''SELECT "Key" FROM "HxKey" WHERE "id" = '2';;''')
    rows = cursor.fetchall()
    Model_Name = rows[0][0]
    # Close the cursor and connection
    cursor.close()
    connection.close()
except Exception as e:
    print(f"Failed to connect: {e}")

# print("初始化模型...")
os.environ["OPENAI_API_KEY"] = OpenAIKey

embeddings = OpenAIEmbeddings(model = "text-embedding-ada-002")
MODEL = Model_Name

def smart_search(query, max_results=5, brave_api_key=None):
    try:
        print("Trying DuckDuckGo...")
        results = duckduckgo_search(query, max_results)
        if results:
            return results
        print("DuckDuckGo returned no results, fallback to Brave Search.")
    except Exception as e:
        print(f"DuckDuckGo failed: {e}")
    
    if brave_api_key is None:
        raise RuntimeError("Brave API key required for fallback search.")
    
    try:
        print("Trying Brave Search...")
        results = brave_search(query, brave_api_key, max_results)
        return results
    except Exception as e:
        print(f"Brave Search failed: {e}")
        return []

def brave_search(query, api_key, max_results=5):
    url = "https://api.search.brave.com/res/v1/web/search"
    headers = {"Accept": "application/json", "X-Subscription-Token": api_key}
    params = {"q": query, "count": max_results}
    response = requests.get(url, headers=headers, params=params)
    response.raise_for_status()
    data = response.json()
    urls = [item["url"] for item in data.get("web", {}).get("results", [])]
    return urls

# DuckDuckGo 搜索（使用 HTML 接口）
def duckduckgo_search(query, max_results):
    urls = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, region='wt-wt', safesearch='Moderate', max_results=max_results):
            url = r.get("href")
            if url and url.startswith("http"):
                urls.append(url)
                if len(urls) >= max_results:
                    break
                time.sleep(5)
    return urls

def cosine_similarity(a, b):
    a = np.array(a)
    b = np.array(b)
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

# 抓取网页正文
def extract_webpage_text(url):
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')

        # 提取文本段落
        paragraphs = soup.find_all('p')
        text = '\n'.join(p.get_text().strip() for p in paragraphs if p.get_text().strip())
        return text
    except Exception as e:
        return f"读取失败：{e}"
    
def clear_web_file_folder(folder_path="./thirdparty/Web_File/"):
    if os.path.exists(folder_path):
        # 删除文件夹里的所有文件和子文件夹，但保留文件夹本身
        for filename in os.listdir(folder_path):
            file_path = os.path.join(folder_path, filename)
            try:
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)      # 删除文件或快捷方式
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path)  # 递归删除文件夹
            except Exception as e:
                print(f"删除文件失败 {file_path}，原因：{e}")
    else:
        os.makedirs(folder_path)  # 如果文件夹不存在就创建

# 使用 OpenAI GPT 总结网页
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

def split_into_n_parts(text_chunks, n=10):
    total = len(text_chunks)
    part_size = total // n
    remainder = total % n

    parts = []
    start = 0
    for i in range(n):
        # 均匀分配余数
        end = start + part_size + (1 if i < remainder else 0)
        part = '。'.join(text_chunks[start:end]) + '。'
        parts.append(part)
        start = end
    return parts

def is_pdf_url(url):
    return url.lower().endswith(".pdf")

# 下载 PDF 到指定目录
def download_pdf(url, save_dir="./thirdparty/Web_File/"):
    try:
        os.makedirs(save_dir, exist_ok=True)
        filename = os.path.basename(url.split('?')[0])  # 去掉URL参数
        save_path = os.path.join(save_dir, filename)

        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=15)
        if response.status_code != 200:
            # print(f"无法下载 {url}，状态码：{response.status_code}")
            return None

        with open(save_path, "wb") as f:
            f.write(response.content)
        # print(f"PDF 已保存到：{save_path}")
        return save_path

    except Exception as e:
        # print(f"下载失败：{e}")
        return None
    
def Answer_With_PDF (f_path):
    print("深度信息解析...")
    poppler_path = "./poppler/poppler-24.08.0/Library/bin/"
    Tesseract_ORC_path = "./TesseractOCR/"
    os.environ["PATH"] += os.pathsep + poppler_path
    os.environ["PATH"] += os.pathsep + Tesseract_ORC_path
    file_path = f_path
    result = {
        "paragraphs": [],
    }
    ### --------- 步骤 1：提取段落 + 表格（结构）---------
    with pdfplumber.open(file_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            # --------- 段落：逐行累积，遇空行就结束一个段落 ---------
            text = page.extract_text()
            if text:
                paragraph = ""
                for line in text.split("\n"):
                    if line.strip():
                        paragraph += line.strip() + " "
                    else:
                        if paragraph:
                            result["paragraphs"].append(paragraph.strip())
                            paragraph = ""
                if paragraph:                       # 处理页尾残段
                    result["paragraphs"].append(paragraph.strip())
                PDF_data = []
                for i in result["paragraphs"]:
                    PDF_data.append(i)
    return PDF_data

def w_main (query):
    prompt_translate_system ="""
    You are an assistant tasked with translating.
    Translate the context into Japanese.
    """

    prompt_translate_user = f"""
    Translate the context into Japanese.
    
    Only need the translation, do not start with "Here is the translation" or anything like that.
    Context: {query}
    """

    query = run_prompt(prompt_translate_system, prompt_translate_user).content
    # 主函数：整合所有步骤
    now = datetime.now()
    text_ym = f"after {now.year} year, month {now.month}th"
    query = query + f" {text_ym}"
    # query = f"What exams are required to apply to Ritsumeikan University? {text_ym}"
    clear_web_file_folder() 
    print("基础检索...")
    BRAVE_API_KEY = Brave_Key
    urls = smart_search(query, max_results=5, brave_api_key=BRAVE_API_KEY)

    prompt_text_system ="""
    You are an assistant tasked for thoroughly analyzing the user's intent and infer the exact question they are trying to ask.
    Only answer in Japanese.
    """
    prompt_text_user = f"""
    You are an assistant tasked for thoroughly analyzing the user's intent and infer the exact question (min = 3; max = 8) they are trying to ask based on a context.
    Only answer in Japanese.
    Respond only with the questions, no additionnal comment.
    Do not start your message by saying "Here are questions" or anything like that.

    Context: {query}
    """
    summary = run_prompt(prompt_text_system, prompt_text_user).content
    parts = [part.strip() for part in re.split(r'[？！?]', summary) if part.strip()]
    # parts = [part.strip() for part in summary.split('?') if part.strip()]
    parts = [f"{query}，{part}" for part in parts]
    print("深度检索...")
    for i in parts:   
        web_url = smart_search(query, max_results=3, brave_api_key=BRAVE_API_KEY)
        for j in web_url:
            urls.append(j)
        time.sleep(2)
    urls = list(dict.fromkeys(urls))
    Web_information = []
    for url in urls:
        if is_pdf_url(url):
            download_pdf(url)
        else:
            print(f"\n 正在处理：{url}")
            text = extract_webpage_text(url)
            if not text or "失败" in text:
                # print("网页内容抓取失败")
                continue
            text = [p.strip() for p in text.split('\n') if p.strip()]
            paragraphs = split_into_n_parts(text, n = 10)
    
            summary_vector = []
            for i in paragraphs:
                summary_vector.append(embeddings.embed_query(i)) 
    
            clf = IsolationForest(contamination=0.3, random_state=42)  # 假设最多1个outlier
            clf.fit(summary_vector)
            scores = clf.decision_function(summary_vector)  # 分数越低越异常
            preds = clf.predict(summary_vector)  # -1 表示异常, 1 表示正常

            # 获取 outlier 的索引
            outlier_indices = [i for i, p in enumerate(preds) if p == -1]
            filtered_paragraphs = [p for i, p in enumerate(paragraphs) if i not in outlier_indices]
            Web_information.append(filtered_paragraphs)
        
    # PDF文件夹路径
    pdf_folder = Path("./thirdparty/Web_File/")  # 用 Path 可以自动适配不同操作系统

    # 遍历文件夹下所有 PDF 文件
    pdf_paths = list(pdf_folder.rglob("*.pdf"))  # 包括子文件夹的 PDF（如只要当前目录可用 glob）
    for pdf_path in pdf_paths:
        Other_info = Answer_With_PDF(str(pdf_path))
        Web_information.append(Other_info)
    
    Web_information_embeddings = [
        [embeddings.embed_query(text) for text in group]
        for group in Web_information
    ]
    
    parts_embeddings = [embeddings.embed_query(str(item)) for item in parts]

    flattened_embeddings = []
    index_map = []

    for i, group in enumerate(Web_information_embeddings):
        for j, embedding in enumerate(group):
            flattened_embeddings.append(embedding)
            index_map.append((i, j))  # 保存原始位置

    # 对每个 parts_embedding 计算最相似的两个
    top_matches_indices = []

    for part_vec in parts_embeddings:
        similarities = [cosine_similarity(part_vec, w_vec) for w_vec in flattened_embeddings]
        top_N_indices = np.argsort(similarities)[-5:][::-1]  # 取最大的两个，按相似度降序
        top_N_original_indices = [index_map[i] for i in top_N_indices]
        top_matches_indices.append(top_N_original_indices)
    used_indices = set()
    for matches in top_matches_indices:
        for idx in matches:
            used_indices.add(idx)

    # 再从所有 Web_information_embeddings 索引中筛选未被使用的
    unused_indices = [idx for idx in index_map if idx not in used_indices]

    Final_Summary = ""
    for i in range (len(parts)):
        Additionally_Files = ""
        for j in range (len(top_matches_indices[i])):
            Additionally_Files = Additionally_Files + str(Web_information[top_matches_indices[i][j][0]][top_matches_indices[i][j][1]]) + "\n"
        prompt_answer_system ="""
            You are an assistant tasked with answering user question.
            Answer the question based only on the following context.
            Only answer in English.
            """
        prompt_answer_user = f"""
            Answer the question based only on the following context, which can include text, tables, and the below image.
            Only need the answer, do not start with "Here is the answer" or "Yes...." anything like that.
            Only answer in English.
            Question: {parts[i]}
            Context: {Additionally_Files}
            """
        Answer_CHN = run_prompt(prompt_answer_system, prompt_answer_user).content
        if Answer_CHN != "NOT":
            Final_Summary = Final_Summary + Answer_CHN + "\n"


    prompt_answer_system ="""
        You are an assistant at a study abroad agency tasked with providing students with necessary and accurate information. 
        You need to compile the following details into detailed and clear context to client.
        Only answer in English.
        """
    prompt_answer_user = f"""
        You are an assistant at a study abroad agency tasked with providing students with necessary and accurate information. 
        You need to summary the following context into detailed and clear context to client.
        Only need the summary, do not start with "Here is the summary" or anything like that.
        Only answer in English.
        Context: {Final_Summary}
        """
    # Answer_Detailed = run_prompt(prompt_answer_system, prompt_answer_user).content   

    Other_information = ""
    for i in range(0, len(unused_indices), 10):
        chunk = unused_indices[i:i+10]
        Remaining_information = ""
        for j in range(len(chunk)):
            Remaining_information = Remaining_information + Web_information[chunk[j][0]][chunk[j][1]] + "\n"
        prompt_answer_system =f"""
        You are an assistant at a study abroad agency tasked with providing students with necessary and accurate information. 
        You need to compile the following details into detailed and clear context to client, but no more than 300 words.
        Only answer in English.
        """
        prompt_answer_user = f"""
        You are an assistant at a study abroad agency tasked with providing students with necessary and accurate information based on the question. 
        You need to summary the following context into detailed and clear context to client, but no more than 300 words.
        Only need the summary, do not start with "Here is the summary" or anything like that.
        Only answer in English.
        Question: {query}
        Context: {Remaining_information}
        """
        Other_Detailed = run_prompt(prompt_answer_system, prompt_answer_user).content
        Other_information = Other_information + Other_Detailed + "\n"
    
    Provided_information = Final_Summary + "\n" + Other_information

    prompt_answer_system =f"""
    You are an assistant tasked context summarization. 
    You need to summary the following context into detailed and clear context.
    Only answer in English.
    """
    prompt_answer_user = f"""
    You are an assistant tasked context summarization. 
    Please summarize the article into a complete process. That is, what needs to be done first, what comes next, and so on, without omitting any important information.
    Only need the summary, do not start with "Here is the summary" or anything like that.
    Only answer in English.
    Context: {Provided_information}
    """
    New_information = run_prompt(prompt_answer_system, prompt_answer_user).content

    prompt_translate_system ="""
    You are an assistant tasked with translating.
    Translate the context into Chinese.
    """

    prompt_translate_user = f"""
    Translate the context into Chinese.
    Only need the translation, do not start with "Here is the translation" or anything like that.
    Context: {New_information}
    """

    Provided_information_CN = run_prompt(prompt_translate_system, prompt_translate_user).content
    Source_link = "\n"
    for i in urls:
        Source_link = Source_link + i + "\n"
    Provided_information_CN = Provided_information_CN + Source_link

    prompt_translate_user = f"""
    Translate the context into Chinese.
    Only need the translation, do not start with "Here is the translation" or anything like that.
    Context: {Provided_information}
    """
    Provided_information_CN_2 = run_prompt(prompt_translate_system, prompt_translate_user).content
    
    return Provided_information_CN, Provided_information_CN_2