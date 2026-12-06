#!/usr/bin/env python3
"""unslop_detect: detector de texto de IA rodando local, por texto e por parágrafo.

Opcional. O gate (unslop_gate.py) não depende disto: ele já traz uma nota de IA própria, sem
dependências. Este script dá a nota de um detector neural.

Detectores:
  unslop      (padrão) badmuriss/unslop-detector-base: Fakespot RoBERTa ajustado para português
              aqui, em ONNX int8 (cerca de 125 MB). Roda em CPU com onnxruntime e tokenizers.
  unslop-large  badmuriss/unslop-detector-large: desklib ajustado para português aqui, 435M,
              melhor com GPU.
  tropa-mini  wasitaigeneratedcom/tropa-mini-ai-text-detector  DeBERTa-v3-large, Apache 2.0
  desklib     desklib/ai-text-detector-v1.01                   DeBERTa-v3-large, MIT
  fakespot    fakespot-ai/roberta-base-ai-text-detection-v1    RoBERTa-base, Apache 2.0
Os três últimos são detectores famosos do Hugging Face Hub, usados sem alteração. Todos menos
o unslop precisam de torch e transformers. Resultados de todos em bench/README.md.

Uso:
  python3 unslop_detect.py texto.md
  python3 unslop_detect.py texto.md --models unslop,tropa-mini
  python3 unslop_detect.py texto.md --json
  UNSLOP_DETECTOR_DIR=/caminho/onnx python3 unslop_detect.py texto.md   # modelo local, sem download

Requer: pip install onnxruntime tokenizers huggingface_hub   (unslop)
        pip install torch transformers                       (os outros)
Saída: 0 quando mediu (a nota é informação, não veredito); 2 em erro de entrada;
3 se faltar dependência ou o modelo não puder ser baixado.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

UNSLOP_REPO = "badmuriss/unslop-detector-base"
HUB_MODELS = {
    "unslop-large": ("badmuriss/unslop-detector-large", "pooled", 512),
    "tropa-mini": ("wasitaigeneratedcom/tropa-mini-ai-text-detector", "pooled", 768),
    "desklib": ("desklib/ai-text-detector-v1.01", "pooled", 768),
    "fakespot": ("fakespot-ai/roberta-base-ai-text-detection-v1", 1, 512),
}
NAMES = ["unslop", *HUB_MODELS]
MIN_WORDS = 40
CHUNK_WORDS = 300


class MissingDependency(Exception):
    pass


def chunks(text: str) -> list[str]:
    """Blocos de até CHUNK_WORDS palavras, cortados em fim de frase."""
    sents = re.split(r"(?<=[.!?…])\s+", text.strip())
    out, cur, n = [], [], 0
    for s in sents:
        w = len(s.split())
        if cur and n + w > CHUNK_WORDS:
            out.append(" ".join(cur))
            cur, n = [], 0
        cur.append(s)
        n += w
    if cur:
        out.append(" ".join(cur))
    return [c for c in out if c.strip()]


def paragraphs(text: str) -> list[tuple[int, str]]:
    """(linha, parágrafo) para blocos de prosa com MIN_WORDS palavras ou mais."""
    out, buf, start = [], [], 1
    for i, line in enumerate(text.splitlines() + [""], 1):
        if line.strip() and not re.match(r"\s*(#|```|\||>)", line):
            if not buf:
                start = i
            buf.append(line.strip())
        elif buf:
            p = " ".join(buf)
            if len(p.split()) >= MIN_WORDS:
                out.append((start, p))
            buf = []
    return out


def unslop_scorer():
    """Detector ajustado aqui, em ONNX int8: só onnxruntime, tokenizers e numpy."""
    try:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
    except ImportError:
        raise MissingDependency("instale onnxruntime e tokenizers: pip install onnxruntime tokenizers huggingface_hub")
    d = os.environ.get("UNSLOP_DETECTOR_DIR")
    if d:
        d = Path(d)
    else:
        try:
            from huggingface_hub import snapshot_download
            d = Path(snapshot_download(UNSLOP_REPO, allow_patterns=["onnx/*"])) / "onnx"
        except ImportError:
            raise MissingDependency("instale huggingface_hub ou aponte UNSLOP_DETECTOR_DIR para a pasta do modelo")
        except Exception as e:  # rede, repositório privado
            raise MissingDependency(f"não consegui baixar {UNSLOP_REPO}: {e}")
    cfg = json.loads((d / "config.json").read_text(encoding="utf-8"))
    tok = Tokenizer.from_file(str(d / "tokenizer.json"))
    tok.enable_truncation(max_length=512)
    tok.enable_padding(pad_id=cfg.get("pad_token_id", 1))
    sess = ort.InferenceSession(str(d / "model_quantized.onnx"), providers=["CPUExecutionProvider"])

    def score(batch):
        out = []
        for s in range(0, len(batch), 8):
            enc = tok.encode_batch(batch[s : s + 8])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            lg = sess.run(None, {"input_ids": ids, "attention_mask": mask})[0]
            out += (1 / (1 + np.exp(-(lg[:, 1] - lg[:, 0])))).tolist()  # softmax[:, 1] das duas classes
        return out

    return score, f"{UNSLOP_REPO} (ONNX int8)"


def hub_scorer(name):
    """Detector do Hub rodando com torch e transformers."""
    try:
        import torch
        from torch import nn
        from transformers import AutoConfig, AutoModel, AutoModelForSequenceClassification, AutoTokenizer, PreTrainedModel
    except ImportError:
        raise MissingDependency("instale torch e transformers: pip install torch transformers")

    class PooledDetector(PreTrainedModel):
        """Classe publicada nos cards de desklib, tropa-mini e unslop-large: DeBERTa com média dos tokens."""

        config_class = AutoConfig

        def __init__(self, config):
            super().__init__(config)
            self.model = AutoModel.from_config(config)
            self.classifier = nn.Linear(config.hidden_size, getattr(config, "detector_num_labels", 1))
            self.post_init()

        def forward(self, input_ids, attention_mask=None):
            h = self.model(input_ids, attention_mask=attention_mask)[0]
            m = attention_mask.unsqueeze(-1).to(h.dtype)
            pooled = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
            return self.classifier(pooled.to(self.classifier.weight.dtype))

    repo, kind, max_len = HUB_MODELS[name]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(repo)
    model = (PooledDetector if kind == "pooled" else AutoModelForSequenceClassification).from_pretrained(repo).to(device).eval()

    @torch.inference_mode()
    def score(batch):
        out = []
        for s in range(0, len(batch), 8):
            enc = tok(batch[s : s + 8], truncation=True, max_length=max_len, padding=True, return_tensors="pt").to(device)
            if kind == "pooled":
                logits = model(enc["input_ids"], attention_mask=enc["attention_mask"]).float()
                if logits.shape[-1] == 1:
                    out += torch.sigmoid(logits.view(-1)).tolist()
                else:
                    out += (1.0 - torch.softmax(logits, -1)[:, 0]).tolist()
            else:
                out += torch.softmax(model(**enc).logits.float(), -1)[:, kind].tolist()
        return out

    return score, repo


def run(text: str, names: list[str]) -> dict:
    pars = paragraphs(text)
    doc_chunks = chunks(re.sub(r"\s+", " ", text))
    weights = [len(c.split()) for c in doc_chunks]
    res = {"models": {}, "paragraphs": [{"line": ln, "words": len(p.split()), "scores": {}} for ln, p in pars]}
    for name in names:
        score, repo = unslop_scorer() if name == "unslop" else hub_scorer(name)
        cs = score(doc_chunks) if doc_chunks else []
        doc = sum(s * w for s, w in zip(cs, weights)) / max(sum(weights), 1) if cs else None
        res["models"][name] = {"repo": repo, "score": None if doc is None else round(doc, 4)}
        if pars:
            for p, s in zip(res["paragraphs"], score([t for _, t in pars])):
                p["scores"][name] = round(s, 4)
    vals = [m["score"] for m in res["models"].values() if m["score"] is not None]
    res["mean"] = round(sum(vals) / len(vals), 4) if vals else None
    for p in res["paragraphs"]:
        p["mean"] = round(sum(p["scores"].values()) / len(p["scores"]), 4) if p["scores"] else None
    return res


def render(res: dict) -> str:
    if res["mean"] is None:
        return "texto curto demais para medir"
    out = [f"{name:<11} P(IA) {m['score']:.2f}   {m['repo']}" for name, m in res["models"].items()]
    if len(res["models"]) > 1:
        out.append(f"{'média':<11} P(IA) {res['mean']:.2f}")
    hot = sorted((p for p in res["paragraphs"] if p["mean"] is not None), key=lambda p: -p["mean"])
    if hot:
        out.append("")
        out.append("parágrafos com mais cara de IA:")
        for p in hot[:5]:
            out.append(f"  L{p['line']:<5} P(IA) {p['mean']:.2f}  ({p['words']} palavras)")
    out.append("")
    out.append("Nota de detector é probabilidade, não prova de autoria.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Detector de texto de IA rodando local.")
    ap.add_argument("file", help="arquivo de texto ou - para stdin")
    ap.add_argument("--models", default="unslop", help=f"lista separada por vírgula: {', '.join(NAMES)}")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    names = [n.strip() for n in a.models.split(",") if n.strip()]
    unknown = [n for n in names if n not in NAMES]
    if unknown:
        print(f"unslop_detect: detector desconhecido: {', '.join(unknown)}", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if a.file == "-" else open(a.file, encoding="utf-8").read()
    except OSError as e:
        print(f"unslop_detect: {e}", file=sys.stderr)
        return 2
    try:
        res = run(text, names)
    except MissingDependency as e:
        print(f"unslop_detect: {e}", file=sys.stderr)
        return 3
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
