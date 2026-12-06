"""Extrai o recorte em português dos benchmarks públicos usados no benchmark do skill.

Fontes (baixadas do Hugging Face para BENCH_DIR/raw):
  - WUJUNCHAO/DetectRL-X (MIT): pares humano x LLM, modelos DeepSeek-V3, Gemini-2.5-Flash,
    GPT-4o e Qwen-Max. Variantes usadas: general, zero_width_insertion, polishing.
  - Genaios/iberautextification (CC BY-NC-ND 4.0): subtask 1, só para métricas, sem
    redistribuir texto.

Saída: BENCH_DIR/data/*.jsonl, um registro por texto com rótulo 0 humano / 1 IA.
"""

import json
import os
import random
import sys
from pathlib import Path

import ijson

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
RAW = BENCH / "raw"
OUT = BENCH / "data"
OUT.mkdir(parents=True, exist_ok=True)
random.seed(13)


def detectrl(variant: str, max_pairs_per_split: int = 3000):
    path = RAW / "detectrl-x" / "Binary" / f"binary_{variant}_open.json"
    rows = {"train": [], "test": []}
    langs = {}
    with open(path, "rb") as fh:
        for i, rec in enumerate(ijson.items(fh, "item")):
            lang = rec.get("lang")
            langs[lang] = langs.get(lang, 0) + 1
            if lang != "portuguese":
                continue
            rows.setdefault(rec.get("split", "train"), []).append(rec)
    print(variant, "idiomas:", langs, file=sys.stderr)
    for split, recs in rows.items():
        random.shuffle(recs)
        recs = recs[:max_pairs_per_split]
        with open(OUT / f"detectrlx_{variant}_{split}.jsonl", "w", encoding="utf-8") as out:
            for k, r in enumerate(recs):
                pid = f"drx-{variant}-{split}-{k}"
                base = {"pair_id": pid, "domain": r.get("domain"), "split": split, "source": f"detectrl-x/{variant}"}
                out.write(json.dumps({**base, "label": 0, "model": "human", "text": r["human_written_text"]}, ensure_ascii=False) + "\n")
                out.write(json.dumps({**base, "label": 1, "model": r.get("model"), "text": r["llm_generated_text"]}, ensure_ascii=False) + "\n")
        print(variant, split, len(recs), "pares", file=sys.stderr)


def iberaut(max_per_label: int = 1500):
    import csv

    csv.field_size_limit(10**9)
    path = RAW / "iberautextification" / "data" / "subtask_1" / "test.tsv"
    keep = {"human": [], "generated": []}
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r.get("language") != "pt":
                continue
            keep.setdefault(r["label"], []).append(r)
    with open(OUT / "iberaut_pt_test.jsonl", "w", encoding="utf-8") as out:
        for lab, recs in keep.items():
            random.shuffle(recs)
            for r in recs[:max_per_label]:
                out.write(json.dumps({
                    "id": r["id"], "label": 0 if lab == "human" else 1, "model": r.get("model") or "human",
                    "domain": r.get("domain"), "source": "iberautextification/subtask1-test", "text": r["text"],
                }, ensure_ascii=False) + "\n")
    print("iberaut pt:", {k: len(v) for k, v in keep.items()}, file=sys.stderr)


if __name__ == "__main__":
    for v in ("general", "zero_width_insertion", "polishing"):
        detectrl(v)
    iberaut()
