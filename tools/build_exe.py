"""Build the standalone Windows executable into dist/ (everything stays inside the project folder)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
local_tmp = os.path.join(ROOT, "build", "tmp")
os.makedirs(local_tmp, exist_ok=True)
os.environ["PYINSTALLER_CONFIG_DIR"] = os.path.join(ROOT, "build", "pyi_config")
os.environ["TEMP"] = os.environ["TMP"] = local_tmp
subprocess.check_call([sys.executable, os.path.join("tools", "make_icon.py")])
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
       "--name", "ShardsOfTheSunkenCrown", "--icon", os.path.join(ROOT, "icon.ico"),
       "--workpath", os.path.join(ROOT, "build"), "--distpath", os.path.join(ROOT, "dist"),
       "--specpath", os.path.join(ROOT, "build"), os.path.join(ROOT, "main.py")]
subprocess.check_call(cmd)
exe = os.path.join(ROOT, "dist", "ShardsOfTheSunkenCrown.exe")
print("built", exe, os.path.getsize(exe) // 1024, "KB")
