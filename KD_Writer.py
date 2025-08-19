import os
import io
from winreg import QueryInfoKey

import openai
from openai import OpenAI
import time
import numpy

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

def polishing(main_query, struc_query, special_query, main_text):
    struc_query_no_spaces = struc_query.replace(" ", "")
    special_query_no_spaces = special_query.replace(" ", "")
    if (struc_query_no_spaces == "") or (struc_query_no_spaces == "你没有输入你的想法！") or (struc_query_no_spaces == "输入你的想法！") or (struc_query_no_spaces == "按需输入要求！"):
        struc_query = "无"
    if (special_query_no_spaces == "") or (special_query_no_spaces == "你没有输入你的想法！") or (special_query_no_spaces == "输入你的想法！") or (special_query_no_spaces == "按需输入要求！"):
        special_query = "无"
        
    user_requirement = f"""
    首要要求：{main_query}
    其余要求：{special_query}
    格式要求：{struc_query}
    """
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into English.
        """
    prompt_translate_user = f"""
        Translate the context into English.
        Do not translate names.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {user_requirement}
        """
    Requirement_Eng = run_prompt(prompt_translate_system, prompt_translate_user).content

    prompt_text_system ="""
    You are an assistant tasked with context polishing .
    Give the polished context.
    Only answer in English.
    """
    prompt_text_user = f"""
    You are an assistant tasked with context polishing .
    Give the polished context.
    Only answer in English.

    Polishing the provided context with the following requirements, no additionnal comment.
    Do not start your message by saying "Here is the context" or anything like that.
    Just give the polished context as it is.

    My requirements: {Requirement_Eng}

    Provided contexts: {main_text}

    """
    Polished_Eng = run_prompt(prompt_text_system, prompt_text_user).content
    
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into Chinese.
        """
    prompt_translate_user = f"""
        Translate the context into Chinese.
        Do not translate names.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {Polished_Eng}
        """
    Polished_CHN = run_prompt(prompt_translate_system, prompt_translate_user).content
    
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into Japanese.
        """
    prompt_translate_user = f"""
        Translate the context into Japanese.
        Do not translate names.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {Polished_Eng}
        """
    Polished_JPN = run_prompt(prompt_translate_system, prompt_translate_user).content
    
    return Polished_Eng, Polished_CHN, Polished_JPN

def WritingStyle (main_query):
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
    
    process_id = 0
    chunk_document = []
    chunk_summary = []
    chunk_vector = []
    for i in result["paragraphs"]:
        chunk_document.append(i)
        element = i
        prompt_text_system ="""
        You are an assistant tasked with summarizing context writing style.
        Give a concise summary of the context writing style.
        Only answer in English.
        """
        prompt_text_user = f"""
        You are an assistant tasked with summarizing context writing style.
        Give a concise summary of the context writing style.
        Only answer in English.

        Respond only with summarizing context writing style, no additionnal comment.
        Do not start your message by saying "Here is a summary" or anything like that.
        Just give the context writing style as it is.

        Table or text chunk: {element}

        """
        summary = run_prompt(prompt_text_system, prompt_text_user)
        chunk_summary.append(summary.content)   
        summary_vector = embeddings.embed_query(summary.content)
        chunk_vector.append(summary_vector)
        process_id = process_id + 1
        print("AI深度解析..." + str(process_id) + "/" + str(len(result["paragraphs"]))) 
        
    print("AI深度理解...") 
    user_input = "I want to know this paper's writing style."
    query_vector = embeddings.embed_query(user_input)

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
        context_text = context_text + chunk_summary[vector_similarity[i]]
        
    prompt_answer_system ="""
        You are an assistant tasked with polishing context writing style.
        Polishing context writing style based only on the following required writing style, do not change the original context's meaning.
        Only answer in English.
        """
    prompt_answer_user = f"""
        Polishing context writing style based only on the following required writing style, do not change the original context's meaning.
        Only answer in English.
        Original context: {main_query} \n
        Required Writing Style: {context_text}
        """
    Polished_Eng = run_prompt(prompt_answer_system, prompt_answer_user).content
    
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into Chinese.
        """
    prompt_translate_user = f"""
        Translate the context into Chinese.
        Do not translate names.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {Polished_Eng}
        """
    Polished_CHN = run_prompt(prompt_translate_system, prompt_translate_user).content
    
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into Japanese.
        """
    prompt_translate_user = f"""
        Translate the context into Japanese.
        Do not translate names.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {Polished_Eng}
        """
    Polished_JPN = run_prompt(prompt_translate_system, prompt_translate_user).content
    
    return Polished_Eng, Polished_CHN, Polished_JPN

def research_proposal (main_query):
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
    
    process_id = 0
    chunk_document = []
    chunk_summary = []
    chunk_vector = []
    for i in result["paragraphs"]:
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
        print("AI深度解析..." + str(process_id) + "/" + str(len(result["paragraphs"]))) 
        
    print("AI深度理解...idea") 
    user_input = "The background of this paper"
    query_vector = embeddings.embed_query(user_input)

    chunk_distance = []
    for i in chunk_vector:
        dist = numpy.linalg.norm(numpy.array(i) - numpy.array(query_vector))
        chunk_distance.append(dist)
    vector_similarity = sorted(range(len(chunk_distance)), key=lambda i: chunk_distance[i])

    print("AI深度理解...idea") 
    context_text_idea = ""
    x_top = 1
    if len(vector_similarity) < 1:
        x_top = len(vector_similarity)
    for i in range(x_top):
        context_text_idea = context_text_idea + chunk_document[vector_similarity[i]]
        
    print("AI深度理解...method") 
    user_input = "The main method of this paper"
    query_vector = embeddings.embed_query(user_input)

    chunk_distance = []
    for i in chunk_vector:
        dist = numpy.linalg.norm(numpy.array(i) - numpy.array(query_vector))
        chunk_distance.append(dist)
    vector_similarity = sorted(range(len(chunk_distance)), key=lambda i: chunk_distance[i])

    print("AI深度理解...method") 
    context_text_method = ""
    x_top = 2
    if len(vector_similarity) < 2:
        x_top = len(vector_similarity)
    for i in range(x_top):
        context_text_method = context_text_method + chunk_document[vector_similarity[i]]
        
    print("AI深度理解...result") 
    user_input = "The result and conclusion of this paper"
    query_vector = embeddings.embed_query(user_input)

    chunk_distance = []
    for i in chunk_vector:
        dist = numpy.linalg.norm(numpy.array(i) - numpy.array(query_vector))
        chunk_distance.append(dist)
    vector_similarity = sorted(range(len(chunk_distance)), key=lambda i: chunk_distance[i])

    print("AI深度理解...result") 
    context_text_result = ""
    x_top = 2
    if len(vector_similarity) < 2:
        x_top = len(vector_similarity)
    for i in range(x_top):
        context_text_result = context_text_result + chunk_document[vector_similarity[i]]
        
    print("AI深度理解...limitation") 
    user_input = "The limitation of this paper"
    query_vector = embeddings.embed_query(user_input)

    chunk_distance = []
    for i in chunk_vector:
        dist = numpy.linalg.norm(numpy.array(i) - numpy.array(query_vector))
        chunk_distance.append(dist)
    vector_similarity = sorted(range(len(chunk_distance)), key=lambda i: chunk_distance[i])

    print("AI深度理解...limitation") 
    context_text_limitation = ""
    x_top = 1
    if len(vector_similarity) < 1:
        x_top = len(vector_similarity)
    for i in range(x_top):
        context_text_limitation = context_text_limitation + chunk_document[vector_similarity[i]]
        
    prompt_answer_system ="""
        You are an assistant tasked with buliding a research proposal.
        Buliding a research proposal must with additional information.
        Only answer in English.
        """
    prompt_answer_user = f"""
        Buliding a research proposal structure, must combine additional information with wanted ideas. 
        Besides, you can add some related additional information with your own.
        Structure: Paragraph 1 (Background), Paragraph 2 (Contributions), Paragraph 3 (Method), Paragraph 4 (Evaluation), Paragraph 5 (Schedule)
        Only answer in English.
        Additional information: 
        Previous study's background: {context_text_idea}\n
        Previous study's method: {context_text_method}\n
        Previous study's result: {context_text_result}\n
        Previous study's limitation: {context_text_limitation}\n
        Wanted ideas: {main_query}
        """
    Answer_Eng = run_prompt(prompt_answer_system, prompt_answer_user).content
     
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
    
    prompt_translate_system ="""
        You are an assistant tasked with translating.
        Translate the context into Japanese.
        """
    prompt_translate_user = f"""
        Translate the context into Japanese.
        Do not translate names.
        Only need the translation, do not start with "Here is the translation" or anything like that.
        Context: {Answer_Eng}
        """
    Answer_JPN = run_prompt(prompt_translate_system, prompt_translate_user).content
    
    return Answer_Eng, Answer_CHN, Answer_JPN  