import os, shutil
os.makedirs("/output", exist_ok=True)
src = "/bot/PREDICTED.json" if os.path.exists("/bot/PREDICTED.json") else "PREDICTED.json"
shutil.copyfile(src, "/output/PREDICTED.json")
