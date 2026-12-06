"""Conjuntos de teste externos do protocolo (bench/PROTOCOL.md). Nenhum entra no treino.

  samambas_pt_test   Samambas/Human_vs_AI_Portuguese (Apache 2.0), inteiro fora do treino
  coling_en_test     COLING 2025 MGT Detection, Task 1, teste em inglês (MIT), amostra estratificada
  detectrlx_en_test  DetectRL-X, split test, inglês, variante general (mesma fonte do treino)

Saída: BENCH_DIR/data/<conjunto>.jsonl, no mesmo formato dos outros conjuntos.
"""

import hashlib
import json
import os
import random
from pathlib import Path

import ijson
import pandas as pd
from huggingface_hub import hf_hub_download

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
RAW = BENCH / "raw"
DATA = BENCH / "data"
MIN_WORDS = 40


def write(name, rows):
    with open(DATA / f"{name}.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    from collections import Counter
    print(name, len(rows), Counter((r["label"], r["model"]) for r in rows).most_common(8))


def samambas():
    df = pd.read_csv(RAW / "samambas" / "human_vs_ai_portuguese.csv")
    df = df[df["Texto"].str.split().str.len() >= MIN_WORDS].drop_duplicates("Texto")
    modern = df[df["Fonte"].isin(["DeepSeek", "ChatGPT", "Gemini"])]
    opens = [df[df["Fonte"] == f].sample(n=1000, random_state=11) for f in ("dolphin-2.9-portuguese", "portuguese_llava")]
    ai = pd.concat([modern, *opens])
    books = df[(df["Label"] == 0) & df["Fonte"].astype(str).str.endswith(".pdf")]
    books = books.sample(n=min(1500, len(books)), random_state=11)
    wiki = df[df["Fonte"] == "Wikipedia-TucanoBR"].sample(n=len(ai) - len(books), random_state=11)
    rows = []
    for _, r in ai.iterrows():
        rows.append({"id": hashlib.md5(r["Texto"].encode()).hexdigest()[:12], "label": 1, "model": r["Fonte"],
                     "domain": "misc", "source": "samambas", "text": r["Texto"]})
    for part, dom in ((books, "book"), (wiki, "wikipedia")):
        for _, r in part.iterrows():
            rows.append({"id": hashlib.md5(r["Texto"].encode()).hexdigest()[:12], "label": 0, "model": "human",
                         "domain": dom, "source": "samambas", "text": r["Texto"]})
    write("samambas_pt_test", rows)


def coling(n=1500):
    p = hf_hub_download("anyangsong/COLING2025-MGT-Detection-Task1", "english/test_set_en_with_label.jsonl",
                        repo_type="dataset", local_dir=RAW / "coling2025")
    rows = [json.loads(l) for l in open(p, encoding="utf-8")]
    # 600 linhas com rótulo humano vêm do MixSet (texto de IA revisado por gente): ambíguas, ficam fora
    rows = [r for r in rows if len(r["text"].split()) >= MIN_WORDS
            and (int(r["label"]) == 1 or r.get("model") == "human")]
    rnd = random.Random(11)
    out = []
    for lab in (0, 1):
        pool = [r for r in rows if int(r["label"]) == lab]
        for r in rnd.sample(pool, n):
            out.append({"id": str(r.get("id", hashlib.md5(r["text"].encode()).hexdigest()[:12])), "label": lab,
                        "model": r.get("model", "human" if lab == 0 else "?"), "domain": r.get("sub_source") or r.get("source", ""),
                        "source": "coling2025/task1-en-test", "text": r["text"]})
    write("coling_en_test", out)


def detectrl_en(n=1500):
    rows, k = [], 0
    with open(RAW / "detectrl-x" / "Binary" / "binary_general_open.json", "rb") as fh:
        for rec in ijson.items(fh, "item"):
            if rec.get("lang") != "english" or rec.get("split") != "test":
                continue
            pid = hashlib.md5(rec["human_written_text"].encode()).hexdigest()[:12]
            rows.append({"id": f"{pid}-h", "pair": pid, "label": 0, "model": "human", "domain": rec["domain"],
                         "source": "detectrl-x/general-test-en", "text": rec["human_written_text"]})
            rows.append({"id": f"{pid}-a", "pair": pid, "label": 1, "model": rec["model"], "domain": rec["domain"],
                         "source": "detectrl-x/general-test-en", "text": rec["llm_generated_text"]})
            k += 1
            if k >= n:
                break
    write("detectrlx_en_test", rows)


if __name__ == "__main__":
    import sys
    for name in sys.argv[1:] or ["samambas", "coling", "detectrl_en"]:
        globals()[name]()
