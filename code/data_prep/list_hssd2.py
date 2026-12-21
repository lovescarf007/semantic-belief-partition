import os, time, traceback
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
from huggingface_hub import HfApi
api = HfApi()
try:
    top = api.list_repo_tree("hssd/hssd-hab", repo_type="dataset", recursive=False)
    for o in top:
        print(o.type, getattr(o,'path',None))
except Exception as e:
    traceback.print_exc()
