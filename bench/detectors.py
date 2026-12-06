"""Detectores de texto de IA usados como juízes: prontos do Hub e o juiz PT treinado aqui.

score(name, texts) -> lista de P(IA) em [0, 1].
"""

import os
from pathlib import Path

import torch
from torch import nn
from transformers import AutoConfig, AutoModel, AutoModelForSequenceClassification, AutoTokenizer, PreTrainedModel

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

HUB = {
    # nome curto: (repo, índice da classe IA, max_len)
    "desklib-v1.01": ("desklib/ai-text-detector-v1.01", "desklib", 768),
    "fakespot-roberta": ("fakespot-ai/roberta-base-ai-text-detection-v1", 1, 512),
    "hello-simpleai-roberta": ("Hello-SimpleAI/chatgpt-detector-roberta", 1, 512),
    "aicodexlab-modernbert": ("AICodexLab/answerdotai-ModernBERT-base-ai-detector", 1, 512),
    "oxidane-tmr": ("Oxidane/tmr-ai-text-detector", 1, 512),
    "openai-roberta-base": ("openai-community/roberta-base-openai-detector", 0, 512),
    "openai-roberta-large": ("openai-community/roberta-large-openai-detector", 0, 512),
    "tropa-mini": ("wasitaigeneratedcom/tropa-mini-ai-text-detector", "pooled", 768),
    "vanguard-modernbert": ("ShantanuT01/vanguard-ai-text-detector", "sigmoid", 512),
    "e5-small-lora": ("MayZhou/e5-small-lora-ai-generated-detector", 1, 512),
    "tabularis-modernbert": ("tabularisai/ai-text-detection", 1, 512),
}
# detectores ajustados aqui (bench/train_detector.py): caminho local, mesma convenção do HUB
LOCAL = {
    "unslop-ft-base": (BENCH / "models" / "ft-base" / "best", 1, 512),
    "unslop-ft-large": (BENCH / "models" / "ft-large" / "best", "desklib", 512),
}
JUDGE_DIR = BENCH / "judge" / "bertimbau-detectrlx-pt"
BINOCULARS = ("Qwen/Qwen2.5-1.5B", "Qwen/Qwen2.5-1.5B-Instruct")
ALL = list(HUB) + ["binoculars-qwen2.5-1.5b", "judge-pt"] + list(LOCAL)


class DesklibAIDetectionModel(PreTrainedModel):
    """Classe dos cards de desklib v1.01 (1 saída) e tropa-mini (4 classes): DeBERTa com média dos tokens."""

    config_class = AutoConfig

    def __init__(self, config):
        super().__init__(config)
        self.model = AutoModel.from_config(config)
        self.classifier = nn.Linear(config.hidden_size, getattr(config, "detector_num_labels", 1))
        self.post_init()

    def forward(self, input_ids, attention_mask=None):
        h = self.model(input_ids, attention_mask=attention_mask)[0]
        m = attention_mask.unsqueeze(-1).expand(h.size()).float()
        pooled = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
        return {"logits": self.classifier(pooled.to(self.classifier.weight.dtype))}


def _load(name):
    if name == "judge-pt":
        tok = AutoTokenizer.from_pretrained(JUDGE_DIR)
        model = AutoModelForSequenceClassification.from_pretrained(JUDGE_DIR)
        return tok, model, 1, 512
    repo, ai_idx, max_len = HUB[name] if name in HUB else LOCAL[name]
    tok = AutoTokenizer.from_pretrained(repo)
    if ai_idx in ("desklib", "pooled"):
        model = DesklibAIDetectionModel.from_pretrained(repo)
    else:
        model = AutoModelForSequenceClassification.from_pretrained(repo)
    return tok, model, ai_idx, max_len


@torch.inference_mode()
def binoculars(texts, batch_size=2, max_len=512):
    """Binoculars (Hans et al., 2024): perplexidade sobre perplexidade cruzada.

    Observador = modelo base, executor = versão instruct, como no artigo. Devolve um score
    em que maior = mais provável IA (o negativo da razão), para usar direto em ROC-AUC.
    """
    from transformers import AutoModelForCausalLM

    obs_id, perf_id = BINOCULARS
    tok = AutoTokenizer.from_pretrained(obs_id)
    tok.padding_side = "right"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    kw = {"dtype": torch.bfloat16}
    obs = AutoModelForCausalLM.from_pretrained(obs_id, **kw).to(DEVICE).eval()
    perf = AutoModelForCausalLM.from_pretrained(perf_id, **kw).to(DEVICE).eval()
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    out = [0.0] * len(texts)
    for k in range(0, len(order), batch_size):
        idx = order[k : k + batch_size]
        enc = tok([texts[i] for i in idx], truncation=True, max_length=max_len, padding=True, return_tensors="pt").to(DEVICE)
        lo = obs(**enc).logits[:, :-1]
        lp = perf(**enc).logits[:, :-1]
        tgt = enc["input_ids"][:, 1:]
        mask = enc["attention_mask"][:, 1:].float()
        ce = torch.zeros_like(mask)
        xent = torch.zeros_like(mask)
        for s in range(0, lp.shape[1], 64):  # float32 em blocos para caber em 12 GB
            lsm = torch.log_softmax(lp[:, s : s + 64].float(), -1)
            ce[:, s : s + 64] = -lsm.gather(-1, tgt[:, s : s + 64, None]).squeeze(-1)
            xent[:, s : s + 64] = -(torch.softmax(lo[:, s : s + 64].float(), -1) * lsm).sum(-1)
            del lsm
        ppl = (ce * mask).sum(1) / mask.sum(1).clamp(min=1)
        x_ppl = (xent * mask).sum(1) / mask.sum(1).clamp(min=1)
        for i, v in zip(idx, (-(ppl / x_ppl)).tolist()):
            out[i] = v
        del lo, lp
    del obs, perf
    torch.cuda.empty_cache()
    return out


@torch.inference_mode()
def score(name, texts, batch_size=16):
    if name.startswith("binoculars"):
        return binoculars(texts)
    tok, model, ai_idx, max_len = _load(name)
    model.to(DEVICE, dtype=torch.bfloat16 if DEVICE == "cuda" else torch.float32).eval()
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    out = [0.0] * len(texts)
    bs = max(1, batch_size // 2) if max_len > 512 else batch_size
    for k in range(0, len(order), bs):
        idx = order[k : k + bs]
        enc = tok([texts[i] for i in idx], truncation=True, max_length=max_len, padding=True, return_tensors="pt").to(DEVICE)
        if ai_idx == "desklib":
            logits = model(enc["input_ids"], attention_mask=enc["attention_mask"])["logits"].float().view(-1)
            probs = torch.sigmoid(logits)
        elif ai_idx == "pooled":  # tropa-mini: 1 - P(humano)
            logits = model(enc["input_ids"], attention_mask=enc["attention_mask"])["logits"].float()
            probs = 1.0 - torch.softmax(logits, -1)[:, 0]
        elif ai_idx == "sigmoid":
            probs = torch.sigmoid(model(**enc).logits.float().view(-1))
        else:
            logits = model(**enc).logits.float()
            probs = torch.softmax(logits, -1)[:, ai_idx]
        for i, p in zip(idx, probs.tolist()):
            out[i] = p
    del model
    torch.cuda.empty_cache()
    return out
