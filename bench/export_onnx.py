"""Exporta um detector ajustado (bench/train_detector.py) para ONNX int8, para rodar em CPU com
onnxruntime e tokenizers, sem torch.

Uso: python bench/export_onnx.py base
Saída: BENCH_DIR/models/ft-<nome>/onnx/{model.onnx, model_quantized.onnx, tokenizer.json, config.json},
no layout do transformers.js (o mesmo arquivo serve o script local e o Space no navegador), e a
concordância entre a versão int8 e a original na validação.
"""

import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))


class Wrap(torch.nn.Module):
    """Logits das duas classes (humano, IA), como o modelo original."""

    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, input_ids, attention_mask):
        return self.m(input_ids=input_ids, attention_mask=attention_mask).logits


def main(name, check_only=False):
    import onnxruntime as ort
    from onnxruntime.quantization import QuantType, quantize_dynamic

    src = BENCH / "models" / f"ft-{name}" / "best"
    out = BENCH / "models" / f"ft-{name}" / "onnx"
    out.mkdir(exist_ok=True)
    if not check_only:
        export(src, out, quantize_dynamic, QuantType)
    check(src, out, ort)


def export(src, out, quantize_dynamic, QuantType):
    tok = AutoTokenizer.from_pretrained(src)
    model = AutoModelForSequenceClassification.from_pretrained(src).eval()
    w = Wrap(model)
    enc = tok(["Um texto curto para exportar.", "Outro texto, um pouco maior, para o eixo dinâmico."],
              padding=True, return_tensors="pt")
    torch.onnx.export(w, (enc["input_ids"], enc["attention_mask"]), out / "model.onnx",
                      input_names=["input_ids", "attention_mask"], output_names=["logits"],
                      dynamic_axes={"input_ids": {0: "b", 1: "t"}, "attention_mask": {0: "b", 1: "t"}, "logits": {0: "b"}},
                      opset_version=17, dynamo=False)
    # MatMul e Gather por canal: P(IA) muda 0,018 na média contra o modelo original (int8_check.json)
    quantize_dynamic(out / "model.onnx", out / "model_quantized.onnx", weight_type=QuantType.QInt8,
                     op_types_to_quantize=["MatMul", "Gather"], per_channel=True)
    tok.backend_tokenizer.save(str(out / "tokenizer.json"))
    shutil.copy(src / "config.json", out / "config.json")


def check(src, out, ort):
    # modelo recarregado do disco: o objeto que passou pelo torch.onnx.export não serve de referência
    tok = AutoTokenizer.from_pretrained(src)
    w = Wrap(AutoModelForSequenceClassification.from_pretrained(src).eval())
    val = [json.loads(l) for l in open(BENCH / "detector" / "val.jsonl", encoding="utf-8")][:400]
    texts = [r["text"] for r in val]
    sess = ort.InferenceSession(str(out / "model_quantized.onnx"), providers=["CPUExecutionProvider"])
    p_t, p_q = [], []
    with torch.inference_mode():
        for s in range(0, len(texts), 16):
            e = tok(texts[s : s + 16], truncation=True, max_length=512, padding=True, return_tensors="pt")
            p_t += torch.softmax(w(e["input_ids"], e["attention_mask"]), -1)[:, 1].tolist()
            lg = sess.run(None, {"input_ids": e["input_ids"].numpy(), "attention_mask": e["attention_mask"].numpy()})[0]
            p_q += (1 / (1 + np.exp(-(lg[:, 1] - lg[:, 0])))).tolist()
    p_t, p_q = np.array(p_t), np.array(p_q)
    from scipy.stats import spearmanr
    rep = {"max_abs_diff": round(float(np.abs(p_t - p_q).max()), 4), "mean_abs_diff": round(float(np.abs(p_t - p_q).mean()), 4),
           "spearman": round(float(spearmanr(p_t, p_q).statistic), 4),
           "same_side_of_0.5": round(float(((p_t >= 0.5) == (p_q >= 0.5)).mean()), 4),
           "size_mb": round((out / "model_quantized.onnx").stat().st_size / 1e6, 1)}
    (out / "int8_check.json").write_text(json.dumps(rep, indent=2))
    print(rep)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "base", check_only="--check-only" in sys.argv)
