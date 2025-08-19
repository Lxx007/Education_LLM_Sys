import os
import io
from winreg import QueryInfoKey

import openai
from openai import OpenAI
import time
import numpy

import shutil
import os
import pdfplumber
import fitz

import psycopg2
from langchain_community.embeddings import OpenAIEmbeddings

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



# print("初始化模型...")
os.environ["OPENAI_API_KEY"] = OpenAIKey

embeddings = OpenAIEmbeddings(model = "text-embedding-ada-002")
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

def Answer_With_PDF ():
    print("文本解析...")
    poppler_path = "./poppler/poppler-24.08.0/Library/bin/"
    Tesseract_ORC_path = "./TesseractOCR/"
    os.environ["PATH"] += os.pathsep + poppler_path
    os.environ["PATH"] += os.pathsep + Tesseract_ORC_path

    PDF_Dir = "./PDFFile/"
    files = [f for f in os.listdir(PDF_Dir) if os.path.isfile(os.path.join(PDF_Dir, f))]
    file_path = os.path.join(PDF_Dir, files[0])

    # 输出目录
    image_dir = "./Image/"
    table_image_dir = os.path.join(image_dir, "Tables")
    os.makedirs(table_image_dir, exist_ok=True)

    result = {
        "paragraphs": [],
        "tables": [],
        "images": [],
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

            # --------- 表格结构：extract_tables() ---------
            for tbl in page.extract_tables():
                result["tables"].append({
                    "page": page_num + 1,
                    "data": tbl
                })

            # --------- 嵌入图片 metadata（只存元信息） ---------
            for img in page.images:
                result["images"].append({
                    "page":   page_num + 1,
                    "x0":     img.get("x0"),
                    "top":    img.get("top"),
                    "x1":     img.get("x1"),
                    "bottom": img.get("bottom"),
                    "name":   img.get("name"),
                    "width":  img.get("x1", 0) - img.get("x0", 0),
                    "height": img.get("bottom", 0) - img.get("top", 0)
                })
    doc = fitz.open(file_path)

    ### --------- 步骤 2：提取普通嵌入图片 ---------
    for page_num in range(len(doc)):
        page = doc[page_num]
        image_list = page.get_images(full=True)
        for img_index, img in enumerate(image_list):
            xref = img[0]
            pix = fitz.Pixmap(doc, xref)
            if pix.alpha:
                pix = fitz.Pixmap(fitz.csRGB, pix)
            image_filename = f"image_p{page_num+1}_i{img_index+1}.png"
            image_path = os.path.join(image_dir, image_filename)
            pix.save(image_path)
            result["images"].append({
                "page": page_num + 1,
                "image_file": image_filename
            })

    return result

def LLM_Process (chunks, user_query_x):
    process_id = 0
    chunk_document = []
    chunk_summary = []
    chunk_vector = []
    for i in chunks["paragraphs"]:
        chunk_document.append(i)
        element = i
        prompt_text_system ="""
        You are an assistant tasked with summarizing tables and text.
        Give a concise summary of the table or text.
        Only answer in English.
        """
        prompt_text_user = f"""
        You are an assistant tasked with summarizing tables and text.
        Give a concise summary of the table or text.
        Only answer in English.

        Respond only with the summary, no additionnal comment.
        Do not start your message by saying "Here is a summary" or anything like that.
        Just give the summary as it is.

        Table or text chunk: {element}

        """
        summary = run_prompt(prompt_text_system, prompt_text_user)
        chunk_summary.append(summary.content)   
        summary_vector = embeddings.embed_query(summary.content)
        chunk_vector.append(summary_vector)
        process_id = process_id + 1
        print("AI深度解析..." + str(process_id) + "/" + str(len(chunks["paragraphs"]))) 
  
    print("AI深度理解...") 
    user_input = user_query_x
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into English.
        """

    prompt_translate_user = f"""
        Translate the context into English.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {user_input}
        """
    Question_CHN = run_prompt(prompt_translate_system, prompt_translate_user).content
    query_vector = embeddings.embed_query(Question_CHN)

    chunk_distance = []
    for i in chunk_vector:
        dist = numpy.linalg.norm(numpy.array(i) - numpy.array(query_vector))
        chunk_distance.append(dist)
    vector_similarity = sorted(range(len(chunk_distance)), key=lambda i: chunk_distance[i])

    print("AI深度理解...") 
    context_text = ""
    x_top = 3
    if len(vector_similarity) < 3:
        x_top = len(vector_similarity)
    for i in range(x_top):
        context_text = context_text + chunk_document[vector_similarity[i]]
    
    prompt_answer_system ="""
        You are an assistant tasked with answering user question.
        Answer the question based only on the following context.
        Only answer in English.
        """
    prompt_answer_user = f"""
        Answer the question based only on the following context, which can include text, tables, and the below image.
        Only answer in English.
        Question: {user_input}
        Context: {context_text}
        """
    Answer_Eng = run_prompt(prompt_answer_system, prompt_answer_user).content

    print("AI中文回答中...") 
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into Chinese.
        """
    prompt_translate_user = f"""
        Translate the context into Chinese.
        Do not translate names.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {Answer_Eng}
        """
    Answer_CHN = run_prompt(prompt_translate_system, prompt_translate_user).content
    
    return Answer_CHN

def LLM_start(user_query_x):
    chunks = Answer_With_PDF ()
    Answer_x = LLM_Process(chunks, user_query_x)
    return Answer_x