import os
import subprocess
import time

script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

def go_comfyui():
    subprocess.Popen(r".\ComfyUI\LaunchComfyUI.bat", shell=True)
    time.sleep(5)
    subprocess.run(r".\ComfyUI\LaunchGUI.bat", shell=True)

