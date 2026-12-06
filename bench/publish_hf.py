"""Publica no Hugging Face, sempre como repositório PRIVADO: os dois detectores, o Space e o corpus
de treino. Abrir para o público é um passo manual, fora deste script.

Uso: python bench/publish_hf.py base large space data
Os cards ficam em bench/hf/<nome>.md e vão como README.md de cada repositório.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
CARDS = ROOT / "bench" / "hf"
REPOS = {
    "base": ("badmuriss/unslop-detector-base", "model"),
    "large": ("badmuriss/unslop-detector-large", "model"),
    "space": ("badmuriss/unslop", "space"),
    "data": ("badmuriss/unslop-detector-data", "dataset"),
}
TEACHERS = ["fakespot-roberta", "desklib-v1.01", "tropa-mini"]
LICENSES = {
    "detectrl-x": "MIT (WUJUNCHAO/DetectRL-X)",
    "ptbr-blogs": "ODC-BY (dataseek/ptbr-blogs, from C4)",
    "agent": "generated for this project with Claude Code and Codex CLI",
}
api = HfApi()


def ensure(name):
    repo, kind = REPOS[name]
    api.create_repo(repo, repo_type=kind, private=True, exist_ok=True, **({"space_sdk": "static"} if kind == "space" else {}))
    return repo, kind


def model(name):
    repo, kind = ensure(name)
    src = BENCH / "models" / f"ft-{name}" / "best"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for f in src.iterdir():
            if f.name != "val_metrics.json":
                shutil.copy(f, tmp / f.name)
        cfg = json.loads((tmp / "config.json").read_text())
        if name == "base":  # rótulos legíveis, usados pelo pipeline e pelo transformers.js
            cfg["id2label"] = {"0": "human", "1": "ai"}
            cfg["label2id"] = {"human": 0, "ai": 1}
            onnx = BENCH / "models" / "ft-base" / "onnx"
            (tmp / "onnx").mkdir()
            for f in ("model_quantized.onnx", "int8_check.json"):
                shutil.copy(onnx / f, tmp / "onnx" / f)
            for f in ("tokenizer.json",):
                shutil.copy(onnx / f, tmp / "onnx" / f)
            (tmp / "onnx" / "config.json").write_text(json.dumps(cfg, indent=2))
        (tmp / "config.json").write_text(json.dumps(cfg, indent=2))
        shutil.copy(src / "val_metrics.json", tmp / "val_metrics.json")
        shutil.copy(CARDS / f"unslop-detector-{name}.md", tmp / "README.md")
        api.upload_folder(repo_id=repo, repo_type=kind, folder_path=tmp, commit_message="unslop detector")
    print("ok", repo)


def space():
    repo, kind = ensure("space")
    subprocess.run([sys.executable, str(ROOT / "space" / "sync.py")], check=True)
    api.upload_folder(repo_id=repo, repo_type=kind, folder_path=ROOT / "space",
                      ignore_patterns=["PRODUCT.md", "sync.py", "models/*", "models", "__pycache__/*"],
                      commit_message="unslop space")
    print("ok", repo)


def data():
    import pandas as pd

    repo, kind = ensure("data")
    caches = [json.loads((BENCH / "detector" / f"teacher__{t}.json").read_text()) for t in TEACHERS]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "data").mkdir()
        for split in ("train", "val"):
            rows = [json.loads(l) for l in open(BENCH / "detector" / f"{split}.jsonl", encoding="utf-8")]
            for r in rows:
                k = hashlib.md5(r["text"].encode("utf-8")).hexdigest()
                for t, c in zip(TEACHERS, caches):
                    r[f"p_{t.replace('-', '_').replace('.', '_')}"] = round(c[k], 4)
                r["license"] = LICENSES[r["source"].split("/")[0].replace("-en", "")]
            df = pd.DataFrame(rows).drop(columns=["group"])
            df.to_parquet(tmp / "data" / f"{split}.parquet", index=False)
        shutil.copy(CARDS / "unslop-detector-data.md", tmp / "README.md")
        api.upload_folder(repo_id=repo, repo_type=kind, folder_path=tmp, commit_message="unslop detector data")
    print("ok", repo)


if __name__ == "__main__":
    for n in sys.argv[1:]:
        {"base": lambda: model("base"), "large": lambda: model("large"), "space": space, "data": data}[n]()
