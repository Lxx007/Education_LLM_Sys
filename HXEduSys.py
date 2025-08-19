import os
import shutil
import sys
from PyQt6.QtWidgets import QComboBox
from PyQt6.QtWidgets import QApplication, QMainWindow, QPushButton, QWidget
from PyQt6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QTextEdit, QApplication
from PyQt6.QtWidgets import QFileDialog, QVBoxLayout, QMessageBox, QProgressDialog
from PyQt6.QtCore import QUrl, QByteArray, pyqtSignal, QObject, QThread,Qt, pyqtSlot
from PyQt6.QtGui import QTextCursor
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QHttpMultiPart, QHttpPart, QNetworkReply
from PyQt6.QtGui import QFont

import psycopg2
from dotenv import load_dotenv
import os
import AI_Graph
import subprocess

import F_Analysis
import KD_Writer
import W_Analysis

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
       
        # 设置窗口标题和大小
        self.setWindowTitle("HxEduSys")
        self.setGeometry(100, 100, 400, 300)  # x, y, width, height
       
        # 创建Title
        self.Label_Sys = QLabel("回響助学系统", self)
        self.Label_Sys.setGeometry(10, 10, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 20))
        
        # 登录用户名
        self.Label_Name = QLabel("用户名:", self)
        self.Label_Name.setGeometry(10, 50, 70, 30)
        self.Label_Name.setFont(QFont('Arial', 15))
        
        # 用户名区
        self.Text_Name = QLineEdit(self)
        self.Text_Name.setGeometry(80, 50, 150, 30)
        
        # 登录密码
        self.Label_Pwd = QLabel("密码:", self)
        self.Label_Pwd.setGeometry(10, 90, 50, 30)
        self.Label_Pwd.setFont(QFont('Arial', 15))
        
        # 密码区
        self.Text_Pwd = QLineEdit(self)
        self.Text_Pwd.setGeometry(80, 90, 150, 30)                  

        # 创建登录按钮
        self.button_Login = QPushButton("登录", self)
        self.button_Login.setGeometry(80, 130, 100, 30)
        self.button_Login.clicked.connect(self.button_Login_clicked)
        
        # 创建注册按钮
        self.button_Reg = QPushButton("注册", self)
        self.button_Reg.setGeometry(80, 170, 100, 30)
        self.button_Reg.clicked.connect(self.button_Reg_clicked)
        
        # Author水印
        self.Label_Sys = QLabel("Author by @ Dr.李晓煦", self)
        self.Label_Sys.setGeometry(200, 200, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 5))

       
    def button_Login_clicked(self,checked=False):
        UserName = self.Text_Name.text()
        Password = self.Text_Pwd.text()
        # Fetch variables
        USER="postgres.wvsidrvvnomfpmfuekkz" 
        PASSWORD="HxEduSys"
        HOST="aws-0-ap-northeast-1.pooler.supabase.com"
        PORT="5432"
        DBNAME="postgres"
        try:
            connection = psycopg2.connect(
                user=USER,
                password=PASSWORD,
                host=HOST,
                port=PORT,
                dbname=DBNAME
            )
            cursor = connection.cursor()

            cursor.execute(f'''SELECT pwd FROM "HxUser" WHERE "name" = '{UserName}';''')
            rows = cursor.fetchall()
            if len(rows) == 0:
                QMessageBox.information(self, "提示", "用户名或者密码错误")
                cursor.close()
                connection.close()
            else:
                if rows[0][0] == Password:
                    cursor.execute(f'''SELECT level FROM "HxUser" WHERE "name" = '{UserName}';''')
                    r_level = cursor.fetchall()
                    Level = r_level[0][0]
                    cursor.execute(f'''SELECT maxcall FROM "HxUser" WHERE "name" = '{UserName}';''')
                    r_maxcall = cursor.fetchall()
                    Max_call = r_maxcall[0][0]
                    cursor.execute(f'''SELECT art FROM "HxUser" WHERE "name" = '{UserName}';''')
                    r_art = cursor.fetchall()
                    art = r_art[0][0]
                    self.hide()
                    self.new_window = SelectWindow(Level, Max_call, art)
                    self.new_window.setFixedSize(300, 300)
                    self.new_window.show()
                    cursor.close()
                    connection.close()
                else:
                    QMessageBox.information(self, "提示", "用户名或者密码错误") 
                    cursor.close()
                    connection.close()
        except Exception as e:
            print(f"Failed to connect: {e}")
            cursor.close()
            connection.close()

    def button_Reg_clicked(self,checked=False):
        QMessageBox.information(self, "通知", "你没有权限！请向老师申请账户！")
        
        # print("按钮被点击了!")
        # 注册逻辑

class LLM_Rewrite_Window(QMainWindow):
    def __init__(self, select_window):
        super().__init__()
        self.select_window = select_window
        # 设置窗口标题和大小
        self.setWindowTitle("HxEduSys")
        self.setGeometry(100, 100, 400, 300)  # x, y, width, height
       
        # 创建Title
        self.Label_Sys = QLabel("回響AI助学系统", self)
        self.Label_Sys.setGeometry(10, 10, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 20))
        
        # 主诉
        self.Label_Main = QLabel("主要诉求(多个项目用分号隔开)", self)
        self.Label_Main.setGeometry(10, 50, 400, 30)
        self.Label_Main.setFont(QFont('Arial', 15))
        
        # 主诉内容
        self.rich_input_main_query = QTextEdit(self)        
        self.rich_input_main_query.setGeometry(10, 80, 280, 100)
        self.rich_input_main_query.setMaximumHeight(150)
        
        # 格式
        self.Label_Style = QLabel("格式要求(多个项目用分号隔开)", self)
        self.Label_Style.setGeometry(10, 200, 400, 30)
        self.Label_Style.setFont(QFont('Arial', 15))
        
        # 格式要求  
        self.rich_input_struc_query = QTextEdit(self)        
        self.rich_input_struc_query.setGeometry(10, 230, 280, 100)
        self.rich_input_struc_query.setMaximumHeight(150)
        
        # 特殊
        self.Label_Special = QLabel("特殊要求(多个项目用分号隔开)", self)
        self.Label_Special.setGeometry(10, 350, 400, 30)
        self.Label_Special.setFont(QFont('Arial', 15))
        
        # 特殊要求
        self.rich_input_special_query = QTextEdit(self)        
        self.rich_input_special_query.setGeometry(10, 380, 280, 100)
        self.rich_input_special_query.setMaximumHeight(150)
        
        # 文风
        self.Label_perfect = QLabel("上传文件（仅PDF）", self)
        self.Label_perfect.setGeometry(10, 500, 400, 30)
        self.Label_perfect.setFont(QFont('Arial', 15))
        
        # 上传开始
        self.upload_button = QPushButton("选择文件", self)
        self.upload_button.setGeometry(80, 530, 150, 30)
        self.upload_button.clicked.connect(self.upload_file)
        layout = QVBoxLayout(self)
        layout.addWidget(self.upload_button)
        self.network_manager = QNetworkAccessManager(self)
            
        # 正文
        self.Label_Main = QLabel("正文", self)
        self.Label_Main.setGeometry(300, 50, 400, 30)
        self.Label_Main.setFont(QFont('Arial', 15))
        
        # 正文
        self.rich_input_main_text = QTextEdit(self)        
        self.rich_input_main_text.setGeometry(300, 80, 280, 400)
        self.rich_input_main_text.setMaximumHeight(102400)
        
        # LLM
        self.Label_LLM = QLabel("AI回答", self)
        self.Label_LLM.setGeometry(600, 50, 400, 30)
        self.Label_LLM.setFont(QFont('Arial', 15))
        
        # LLM
        self.rich_input_llm = QTextEdit(self)     
        self.rich_input_llm.setReadOnly(True)
        self.rich_input_llm.setGeometry(600, 80, 280, 400)
        self.rich_input_llm.setMaximumHeight(102400)
        
        # 创建登录按钮
        self.button_AIpower = QPushButton("AI助力", self)
        self.button_AIpower.setGeometry(530, 530, 100, 30)
        self.button_AIpower.clicked.connect(self.check_target_folder)
        
        # Mode
        self.Label_LLM = QLabel("选择模式", self)
        self.Label_LLM.setGeometry(300, 500, 120, 30)
        self.Label_LLM.setFont(QFont('Arial', 15))
        self.combo = QComboBox(self)
        self.combo.setGeometry(300, 530, 120, 30)
        self.combo.addItems(["无","研究计划书框架", "改写", "文风匹配"])
        self.combo.currentTextChanged.connect(self.on_selection_changed)

        # 创建返回按钮
        self.button_back = QPushButton("返回", self)
        self.button_back.setGeometry(780, 550, 60, 30)
        self.button_back.clicked.connect(self.button_back_click)
        
        # Author水印
        self.Label_Sys = QLabel("Author by @ Dr.李晓煦", self)
        self.Label_Sys.setGeometry(820, 580, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 5))   
        
        #Initial Setting
        self.button_AIpower.setEnabled(False)
        self.rich_input_main_text.setReadOnly(True)
        self.rich_input_main_text.setPlainText("请选择模式")
        self.upload_button.setEnabled(False)
        self.rich_input_special_query.setReadOnly(True)
        self.rich_input_struc_query.setReadOnly(True)
        self.rich_input_main_query.setReadOnly(True)
        
    def on_selection_changed(self, text):
        selected_text = self.combo.currentText()
        if selected_text == "无":
            self.Label_LLM.setText("选择模式")
            self.button_AIpower.setEnabled(False)
            self.rich_input_main_text.setReadOnly(True)
            self.rich_input_main_text.setPlainText("请选择模式")
            self.upload_button.setEnabled(False)
            self.rich_input_special_query.setReadOnly(True)
            self.rich_input_special_query.setPlainText("请选择模式")
            self.rich_input_struc_query.setReadOnly(True)
            self.rich_input_struc_query.setPlainText("请选择模式")
            self.rich_input_main_query.setReadOnly(True)
            self.rich_input_main_query.setPlainText("请选择模式")
        elif selected_text == "研究计划书框架":
            self.Label_LLM.setText("请上传目标研究")
            self.button_AIpower.setEnabled(True)
            self.rich_input_main_text.setReadOnly(False)
            self.rich_input_main_text.setPlainText("输入你的想法！")
            self.upload_button.setEnabled(True)
            self.rich_input_special_query.setReadOnly(True)
            self.rich_input_special_query.setPlainText("无需输入")
            self.rich_input_struc_query.setReadOnly(True)
            self.rich_input_struc_query.setPlainText("无需输入")
            self.rich_input_main_query.setReadOnly(True)
            self.rich_input_main_query.setPlainText("无需输入")
        elif selected_text == "改写":
            self.Label_LLM.setText("请输入目标")
            self.button_AIpower.setEnabled(True)
            self.rich_input_main_text.setReadOnly(False)
            self.rich_input_main_text.setPlainText("输入需要改写的文章！")
            self.upload_button.setEnabled(False)
            self.rich_input_special_query.setReadOnly(False)
            self.rich_input_special_query.setPlainText("按需输入要求！")
            self.rich_input_struc_query.setReadOnly(False)
            self.rich_input_struc_query.setPlainText("按需输入要求！")
            self.rich_input_main_query.setReadOnly(False)
            self.rich_input_main_query.setPlainText("按需输入要求！")
        elif selected_text == "文风匹配":
            self.Label_LLM.setText("上传目标文风")
            self.button_AIpower.setEnabled(True)
            self.rich_input_main_text.setReadOnly(False)
            self.rich_input_main_text.setPlainText("输入需要改写的文章！")
            self.upload_button.setEnabled(True)
            self.rich_input_special_query.setReadOnly(True)
            self.rich_input_special_query.setPlainText("无需输入")
            self.rich_input_struc_query.setReadOnly(True)
            self.rich_input_struc_query.setPlainText("无需输入")
            self.rich_input_main_query.setReadOnly(True)
            self.rich_input_main_query.setPlainText("无需输入")
        
        
    def button_back_click(self,checked=False):
        self.hide()
        self.select_window.show() 
        
    @pyqtSlot()
    def upload_file(self,checked=False):
        """
        只让用户选择 PDF 文件，选择后保存到 TARGET_DIR。
        """
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 PDF 文件",
            "",                       # 起始目录
            "PDF Files (*.pdf)"       # 过滤器 – 只显示 PDF
        )

        if file_path:
            # 双重保险：再判断一下后缀
            if not file_path.lower().endswith(".pdf"):
                QMessageBox.warning(self, "格式错误", "请选择 *.pdf* 文件")
                return
            self._save_to_folder(file_path)
            
    def _save_to_folder(self, src_path: str,checked=False):
        """
        把选中的 PDF 复制到 TARGET_DIR。
        """
        TARGET_DIR = "./PDFFile/"
        try:
            # 创建或确认目标文件夹存在
            os.makedirs(TARGET_DIR, exist_ok=True)

            # 1️⃣ 清空目标文件夹
            for filename in os.listdir(TARGET_DIR):
                file_path = os.path.join(TARGET_DIR, filename)
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)  # 删除文件或符号链接
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path)  # 删除子目录
            folder_path="./Image/"        
            if os.path.exists(folder_path):
                for filename in os.listdir(folder_path):
                    file_path = os.path.join(folder_path, filename)
                    try:
                        if os.path.isfile(file_path) or os.path.islink(file_path):
                            os.unlink(file_path)  # 删除文件或符号链接
                        elif os.path.isdir(file_path):
                            shutil.rmtree(file_path)  # 递归删除子目录
                    except Exception as e:
                        print(f"删除 {file_path} 时出错: {e}")
            else:
                print("路径不存在，已创建：", folder_path)
                os.makedirs(folder_path)

            # 2️⃣ 复制新文件进去
            dst_path = os.path.join(TARGET_DIR, os.path.basename(src_path))
            shutil.copy2(src_path, dst_path)

            QMessageBox.information(
                self,
                "上传成功",
                f"文件已保存"
            )

        except Exception as e:
            QMessageBox.critical(
                self,
                "保存失败",
                f"保存文件时出错：{e}"
            )
            
    @pyqtSlot()
    def check_target_folder(self,checked=False):
        # 文件夹不存在或为空
        TARGET_DIR = "./PDFFile/"
        if not os.path.exists(TARGET_DIR) or not os.listdir(TARGET_DIR):
            QMessageBox.information(self, "提示", "目标文件夹为空，尚未有文件。")
            return

        # 文件夹有内容：列出文件名
        file_list = os.listdir(TARGET_DIR)
        file_names = "\n".join(file_list)

        reply = QMessageBox.question(
            self,
            "发现文件",
            f"上传的文件是：\n{file_names}\n\n是否继续下一步？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.button_AIpower_click()   # 继续下一步逻辑
        # 选择 No 则不执行任何操作
        
    def button_AIpower_click(self,checked=False):
        selected_text = self.combo.currentText()
        self.button_AIpower.setEnabled(False)
        if selected_text == "研究计划书框架":
            content = self.rich_input_main_text.toPlainText()
            content_no_spaces = content.replace(" ", "")
            if (content_no_spaces == "") or (content_no_spaces == "你没有输入你的想法！") or (content_no_spaces == "输入你的想法！"):
                QMessageBox.information(self, "警告", "你没有输入你的想法！")
                self.rich_input_main_text.setPlainText("你没有输入你的想法！")   
                self.button_AIpower.setEnabled(True) 
            else:
                self.wait_dialog = QProgressDialog("请稍后…", None, 0, 0, self)
                self.wait_dialog.setWindowTitle("AI正在努力回答")
                self.wait_dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
                self.wait_dialog.setCancelButton(None)
                self.wait_dialog.setMinimumDuration(0)   # 立即显示
                self.wait_dialog.show()
                # 启动线程执行外部函数
                main_text_input = self.rich_input_main_text.toPlainText()
                Answer_Eng, Answer_CHN, Answer_JPN = KD_Writer.research_proposal(main_text_input)
                if self.wait_dialog is not None:
                    self.wait_dialog.close()               # 自动关闭“请稍后”框
                    self.wait_dialog = None
                answer_all = "英语：\n" + Answer_Eng + "\n中文：\n" + Answer_CHN + "\n日语：\n" + Answer_JPN
                self.rich_input_llm.setPlainText(answer_all)
                self.button_AIpower.setEnabled(True)
                QMessageBox.information(self, "完成", "AI完成助力")
            
        elif selected_text == "改写":
            content = self.rich_input_main_text.toPlainText()
            content_no_spaces = content.replace(" ", "")
            if (content_no_spaces == "") or (content_no_spaces == "你没有输入需要改写的文章！") or (content_no_spaces == "输入需要改写的文章！"):
                QMessageBox.information(self, "警告", "你没有输入需要改写的文章！")
                self.rich_input_main_text.setPlainText("你没有输入需要改写的文章！")   
                self.button_AIpower.setEnabled(True) 
            else:
                content2 = self.rich_input_main_query.toPlainText()
                content2_no_spaces = content2.replace(" ", "")
                if (content2_no_spaces == "") or (content2_no_spaces == "必须有主诉！") or (content2_no_spaces == "按需输入要求！"):
                    QMessageBox.information(self, "警告", "必须有主诉！")
                    self.rich_input_main_query.setPlainText("必须有主诉！")   
                    self.button_AIpower.setEnabled(True) 
                else:
                    self.wait_dialog = QProgressDialog("请稍后…", None, 0, 0, self)
                    self.wait_dialog.setWindowTitle("AI正在努力回答")
                    self.wait_dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
                    self.wait_dialog.setCancelButton(None)
                    self.wait_dialog.setMinimumDuration(0)   # 立即显示
                    self.wait_dialog.show()
                    # 启动线程执行外部函数
                    main_text_input = self.rich_input_main_text.toPlainText()
                    struc_query_input = self.rich_input_struc_query.toPlainText()
                    special_query_input = self.rich_input_special_query.toPlainText()
                    main_query_input = self.rich_input_main_query.toPlainText()
                    answer_Eng, answer_CHN, answer_JPN = KD_Writer.polishing(main_query_input, struc_query_input, special_query_input, main_text_input)
                    if self.wait_dialog is not None:
                        self.wait_dialog.close()               # 自动关闭“请稍后”框
                        self.wait_dialog = None
                    self.button_AIpower.setEnabled(True)
                    answer_all = "英语：\n" + answer_Eng + "\n中文：\n" + answer_CHN + "\n日语：\n" + answer_JPN
                    self.rich_input_llm.setPlainText(answer_all)
                    QMessageBox.information(self, "完成", "AI完成助力")
                    
        elif selected_text == "文风匹配":
            content = self.rich_input_main_text.toPlainText()
            content_no_spaces = content.replace(" ", "")
            if (content_no_spaces == "") or (content_no_spaces == "你没有输入需要改写的文章！") or (content_no_spaces == "输入需要改写的文章！"):
                self.rich_input_main_text.setPlainText("你没有输入需要改写的文章！")   
                QMessageBox.information(self, "警告", "你没有输入需要改写的文章！")
                self.button_AIpower.setEnabled(True) 
            else:
                self.wait_dialog = QProgressDialog("请稍后…", None, 0, 0, self)
                self.wait_dialog.setWindowTitle("AI正在努力回答")
                self.wait_dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
                self.wait_dialog.setCancelButton(None)
                self.wait_dialog.setMinimumDuration(0)   # 立即显示
                self.wait_dialog.show()
                # 启动线程执行外部函数
                main_text_input = self.rich_input_main_text.toPlainText()
                answer_Eng, answer_CHN, answer_JPN = KD_Writer.WritingStyle(main_text_input)
                if self.wait_dialog is not None:
                    self.wait_dialog.close()               # 自动关闭“请稍后”框
                    self.wait_dialog = None
                answer_all = "英语：\n" + answer_Eng + "\n中文：\n" + answer_CHN + "\n日语：\n" + answer_JPN
                self.rich_input_llm.setPlainText(answer_all)
                self.button_AIpower.setEnabled(True)
                QMessageBox.information(self, "完成", "AI完成助力")  

class SelectWindow(QMainWindow):
    def __init__(self, Level, Max_call, art, checked=False):
        super().__init__()
        if Max_call != -999:
            self.Level = Level
            self.Max_call = 20
            self.art = art
 
        # 设置窗口标题和大小
        self.setWindowTitle("HxEduSys")
        self.setGeometry(100, 100, 400, 300)  # x, y, width, height
       
        # 创建Title
        self.Label_Sys = QLabel("回響AI助学系统", self)
        self.Label_Sys.setGeometry(10, 10, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 20))        
        
        # 创建按钮
        self.button_Docu_Analysis = QPushButton("文章解读", self)
        self.button_Docu_Analysis.setGeometry(80, 70, 100, 30)           
        self.button_Docu_Analysis.clicked.connect(self.button_Docu_Analysis_click)
        
        # 创建按钮
        self.button_Document_Rewrite = QPushButton("文章改写", self)
        self.button_Document_Rewrite.setGeometry(80, 120, 100, 30)
        self.button_Document_Rewrite.clicked.connect(self.button_Document_Rewrite_click)
        
        # 创建按钮
        self.button_AI_QA = QPushButton("考学问答", self)
        self.button_AI_QA.setGeometry(80, 180, 100, 30)
        self.button_AI_QA.clicked.connect(self.button_AI_QA_click)
        
        # 创建按钮
        self.button_Art = QPushButton("艺术灵感", self)
        self.button_Art.setGeometry(80, 230, 100, 30)
        self.button_Art.clicked.connect(self.button_Art_click)
        
        self.button_Docu_Analysis.setHidden(True)
        self.button_Document_Rewrite.setHidden(True)
        self.button_AI_QA.setHidden(True)
        self.button_Art.setHidden(True)
        
        if self.Max_call == 0:
            self.button_Docu_Analysis.setHidden(True)
            self.button_Document_Rewrite.setHidden(True)
            self.button_AI_QA.setHidden(True)
            self.button_Art.setHidden(True)
        else:
            if self.Level == 3:
                self.button_Docu_Analysis.setHidden(False)
                self.button_Document_Rewrite.setHidden(False)
                self.button_AI_QA.setHidden(False)
            elif self.Level == 2:
                self.button_Docu_Analysis.setHidden(False)
                self.button_Document_Rewrite.setHidden(True)
                self.button_AI_QA.setHidden(False)
            elif self.Level == 1:
                self.button_Docu_Analysis.setHidden(False)
                self.button_Document_Rewrite.setHidden(True)
                self.button_AI_QA.setHidden(True)
            elif self.Level == 0:
                self.button_Docu_Analysis.setHidden(True)
                self.button_Document_Rewrite.setHidden(True)
                self.button_AI_QA.setHidden(True)
            if self.art == True:
                self.button_Art.setHidden(False)
            else:
                self.button_Art.setHidden(True)
                
                
                              
        # Author水印
        self.Label_Sys = QLabel("Author by @ Dr.李晓煦", self)
        self.Label_Sys.setGeometry(820, 580, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 5))
            
    def button_Docu_Analysis_click(self,checked=False):
        # 登录逻辑
        self.hide()
        self.new_window = LLM_Analysis_Window(self)
        self.new_window.setFixedSize(900, 600)
        self.new_window.show()

    def button_Document_Rewrite_click(self,checked=False):
        # 登录逻辑
        self.hide()
        self.new_window = LLM_Rewrite_Window(self)
        self.new_window.setFixedSize(900, 600)
        self.new_window.show()

    def button_AI_QA_click(self,checked=False):
        # 登录逻辑
        self.hide()
        self.new_window = Internet_Chain(self)
        self.new_window.setFixedSize(900, 600)
        self.new_window.show()
        
    def button_Art_click(self,checked=False):
        AI_Graph.go_comfyui()

class LLM_Analysis_Window(QMainWindow):
    def __init__(self, select_window):
        super().__init__()
        self.select_window = select_window
         # 设置窗口标题和大小
        self.setWindowTitle("HxEduSys")
        self.setGeometry(100, 100, 400, 300)  # x, y, width, height
       
        # 创建Title
        self.Label_Sys = QLabel("回響AI助学系统", self)
        self.Label_Sys.setGeometry(10, 10, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 20))
        
        # 主诉
        self.Label_Main = QLabel("诉求", self)
        self.Label_Main.setGeometry(10, 50, 400, 30)
        self.Label_Main.setFont(QFont('Arial', 15))
        
        # 主诉内容
        self.rich_input_main_query = QTextEdit(self)        
        self.rich_input_main_query.setGeometry(10, 80, 280, 100)
        self.rich_input_main_query.setMaximumHeight(150)
        
        
        # 文风
        self.Label_perfect = QLabel("上传文件（仅PDF）", self)
        self.Label_perfect.setGeometry(10, 200, 400, 30)
        self.Label_perfect.setFont(QFont('Arial', 15))
        
        # 上传开始
        self.upload_button = QPushButton("选择文件", self)
        self.upload_button.setGeometry(80, 230, 150, 30)
        self.upload_button.clicked.connect(self.upload_file)
        # 添加到布局
        layout = QVBoxLayout(self)
        layout.addWidget(self.upload_button)
        # self.network_manager = QNetworkAccessManager(self)           
        
        # LLM
        self.Label_LLM = QLabel("AI回答", self)
        self.Label_LLM.setGeometry(300, 50, 400, 30)
        self.Label_LLM.setFont(QFont('Arial', 15))
        
        # LLM
        self.rich_input_llm = QTextEdit(self)     
        self.rich_input_llm.setReadOnly(True)
        self.rich_input_llm.setGeometry(300, 80, 550, 430)
        self.rich_input_llm.setMaximumHeight(102400)
        
        # 创建登录按钮
        self.button_AIpower = QPushButton("AI助力", self)
        self.button_AIpower.setGeometry(530, 530, 100, 30)
        self.button_AIpower.clicked.connect(self.check_target_folder)
        
        # 创建返回按钮
        self.button_back = QPushButton("返回", self)
        self.button_back.setGeometry(80, 500, 150, 30)
        self.button_back.clicked.connect(self.button_back_click)
        
        # Author水印
        self.Label_Sys = QLabel("Author by @ Dr.李晓煦", self)
        self.Label_Sys.setGeometry(820, 580, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 5))       
        
    def button_back_click(self,checked=False):
        self.hide()
        self.select_window.show()
              
    @pyqtSlot()
    def upload_file(self,checked=False):
        """
        只让用户选择 PDF 文件，选择后保存到 TARGET_DIR。
        """
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 PDF 文件",
            "",                       # 起始目录
            "PDF Files (*.pdf)"       # 过滤器 – 只显示 PDF
        )

        if file_path:
            # 双重保险：再判断一下后缀
            if not file_path.lower().endswith(".pdf"):
                QMessageBox.warning(self, "格式错误", "请选择 *.pdf* 文件")
                return
            self._save_to_folder(file_path)
            
    def _save_to_folder(self, src_path: str,checked=False):
        """
        把选中的 PDF 复制到 TARGET_DIR。
        """
        TARGET_DIR = "./PDFFile/"
        try:
            # 创建或确认目标文件夹存在
            os.makedirs(TARGET_DIR, exist_ok=True)

            # 1️⃣ 清空目标文件夹
            for filename in os.listdir(TARGET_DIR):
                file_path = os.path.join(TARGET_DIR, filename)
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)  # 删除文件或符号链接
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path)  # 删除子目录
                    
            folder_path="./Image/"        
            if os.path.exists(folder_path):
                for filename in os.listdir(folder_path):
                    file_path = os.path.join(folder_path, filename)
                    try:
                        if os.path.isfile(file_path) or os.path.islink(file_path):
                            os.unlink(file_path)  # 删除文件或符号链接
                        elif os.path.isdir(file_path):
                            shutil.rmtree(file_path)  # 递归删除子目录
                    except Exception as e:
                        print(f"删除 {file_path} 时出错: {e}")
            else:
                print("路径不存在，已创建：", folder_path)
                os.makedirs(folder_path)

            # 2️⃣ 复制新文件进去
            dst_path = os.path.join(TARGET_DIR, os.path.basename(src_path))
            shutil.copy2(src_path, dst_path)

            QMessageBox.information(
                self,
                "上传成功",
                f"文件已保存"
            )

        except Exception as e:
            QMessageBox.critical(
                self,
                "保存失败",
                f"保存文件时出错：{e}"
            )
            
    @pyqtSlot()
    def check_target_folder(self,checked=False):
        # 文件夹不存在或为空
        TARGET_DIR = "./PDFFile/"
        if not os.path.exists(TARGET_DIR) or not os.listdir(TARGET_DIR):
            QMessageBox.information(self, "提示", "目标文件夹为空，尚未有文件。")
            return

        # 文件夹有内容：列出文件名
        file_list = os.listdir(TARGET_DIR)
        file_names = "\n".join(file_list)

        reply = QMessageBox.question(
            self,
            "发现文件",
            f"上传的文件是：\n{file_names}\n\n是否继续下一步？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.button_AIpower_click()   # 继续下一步逻辑
        # 选择 No 则不执行任何操作
        
    def button_AIpower_click(self,checked=False):
        self.button_AIpower.setEnabled(False) 
        self.button_back.setEnabled(False) 
        content = self.rich_input_main_query.toPlainText()
        content_no_spaces = content.replace(" ", "")
        if (content_no_spaces == "" or content_no_spaces == "你没有输入你想要问的问题！"):
            self.rich_input_llm.setPlainText("你没有输入你想要问的问题！")   
            self.button_AIpower.setEnabled(True) 
            self.button_back.setEnabled(True) 
        else:
            self.wait_dialog = QProgressDialog("请稍后…", None, 0, 0, self)
            self.wait_dialog.setWindowTitle("AI正在努力回答")
            self.wait_dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
            self.wait_dialog.setCancelButton(None)
            self.wait_dialog.setMinimumDuration(0)   # 立即显示
            self.wait_dialog.show()
            # 启动线程执行外部函数
            answer = F_Analysis.LLM_start(content)
            if self.wait_dialog is not None:
                self.wait_dialog.close()               # 自动关闭“请稍后”框
                self.wait_dialog = None
            self.rich_input_llm.setPlainText(answer)
            self.button_AIpower.setEnabled(True)
            self.button_back.setEnabled(True) 
            QMessageBox.information(self, "完成", "AI完成助力")
            
class Internet_Chain(QMainWindow):
    def __init__(self, select_window):
        super().__init__()
        self.select_window = select_window
         # 设置窗口标题和大小
        self.setWindowTitle("HxEduSys")
        self.setGeometry(100, 100, 400, 300)  # x, y, width, height
       
        # 创建Title
        self.Label_Sys = QLabel("回響AI助学系统", self)
        self.Label_Sys.setGeometry(10, 10, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 20))
        
        # 主诉
        self.Label_Main = QLabel("请提问", self)
        self.Label_Main.setGeometry(10, 50, 400, 30)
        self.Label_Main.setFont(QFont('Arial', 15))
        
        # 主诉内容
        self.rich_input_main_query = QTextEdit(self)        
        self.rich_input_main_query.setGeometry(10, 80, 280, 100)
        self.rich_input_main_query.setMaximumHeight(150)
        
        # LLM
        self.Label_LLM = QLabel("AI回答", self)
        self.Label_LLM.setGeometry(300, 50, 400, 30)
        self.Label_LLM.setFont(QFont('Arial', 15))
        
        # LLM
        self.rich_input_llm = QTextEdit(self)     
        self.rich_input_llm.setReadOnly(True)
        self.rich_input_llm.setGeometry(300, 80, 550, 430)
        self.rich_input_llm.setMaximumHeight(102400)
        
        # 创建登录按钮
        self.button_AIpower = QPushButton("AI助力", self)
        self.button_AIpower.setGeometry(530, 530, 100, 30)
        self.button_AIpower.clicked.connect(self.w_ana_calling)
        
        # 创建返回按钮
        self.button_back = QPushButton("返回", self)
        self.button_back.setGeometry(80, 500, 150, 30)
        self.button_back.clicked.connect(self.button_back_click)
        
        # Author水印
        self.Label_Sys = QLabel("Author by @ Dr.李晓煦", self)
        self.Label_Sys.setGeometry(820, 580, 400, 30)
        self.Label_Sys.setFont(QFont('Arial', 5))       
        
    def button_back_click(self,checked=False):
        self.hide()
        self.select_window.show()
        
    def w_ana_calling(self,checked=False):
        self.button_AIpower.setEnabled(False) 
        self.button_back.setEnabled(False)
        content = self.rich_input_main_query.toPlainText()
        self.wait_dialog = QProgressDialog("请稍后…", None, 0, 0, self)
        self.wait_dialog.setWindowTitle("AI正在努力回答")
        self.wait_dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.wait_dialog.setCancelButton(None)
        self.wait_dialog.setMinimumDuration(0)   # 立即显示
        self.wait_dialog.show()
        shortT, longT = W_Analysis.w_main(content)
        TestT = "简略版: \n" + shortT + "\n" + "-"*20 + "\n" + "详细版: \n" + longT
        self.rich_input_llm.setPlainText(TestT)
        self.button_AIpower.setEnabled(True) 
        self.button_back.setEnabled(True)
       
def Core():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.setFixedSize(280, 230)
    window.show()
    sys.exit(app.exec())
