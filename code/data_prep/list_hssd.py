import os, time, json
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
from huggingface_hub import HfApi
api = HfApi()
for attempt in range(6):
    try:
        info = api.repo_info("hssd/hssd-hab", repo_type="dataset")
        print("INFO ok sha=", info.sha[:8])
        break
    except Exception as e:
        print("try", attempt, type(e).__name__, str(e)[:80])
        time.sleep(5)
# 逐级列：只列顶层
def ls(path=""):
    out = api.list_repo_tree("hssd/hssd-hab", repo_type="dataset", path=path, recursive=False)
    return out
for attempt in range(5):
    try:
        top = list(ls(""))
        print("top-level:", [(o.path, o.type) for o in top][:30])
        break
    except Exception as e:
        print("ls retry", attempt, type(e).__name__)
        time.sleep(6)
