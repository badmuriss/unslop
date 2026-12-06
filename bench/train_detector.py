"""Ajuste fino de dois detectores famosos do Hub para português, com os hiperparâmetros fixados em
bench/PROTOCOL.md antes do treino.

  base   fakespot-ai/roberta-base-ai-text-detection-v1 (125M, Apache 2.0): leve, roda em CPU
  large  desklib/ai-text-detector-v1.01 (435M, MIT): o detector de texto mais baixado do Hub

Alvo suave: 0,5 x rótulo + 0,5 x média de P(IA) dos professores (desklib, Fakespot, tropa-mini).
O checkpoint salvo é o de menor perda na validação, medida a cada 500 passos. Os conjuntos de
teste não são lidos aqui.

Uso: python bench/train_detector.py base [large]
Saída: BENCH_DIR/models/ft-<nome>/best (save_pretrained, mesma arquitetura do modelo de origem).
"""

import hashlib
import json
import math
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import roc_auc_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

sys.path.insert(0, str(Path(__file__).resolve().parent))
from detectors import DesklibAIDetectionModel  # noqa: E402

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
DET = BENCH / "detector"
TEACHERS = ["fakespot-roberta", "desklib-v1.01", "tropa-mini"]
CONFIGS = {
    "base": {"repo": "fakespot-ai/roberta-base-ai-text-detection-v1", "kind": "seqcls", "lr": 2e-5, "bs": 16,
             "accum": 1, "epochs": 2, "ckpt": False},
    # large: Adam de 8 bits e matriz de embeddings congelada para caber nos ~6 GB livres da GPU
    # (emenda registrada em PROTOCOL.md antes do treino)
    "large": {"repo": "desklib/ai-text-detector-v1.01", "kind": "desklib", "lr": 1e-5, "bs": 8,
              "accum": 2, "epochs": 1, "ckpt": True, "adam8": True, "freeze_emb": True},
}
MAX_LEN = 512
WARMUP = 0.06
WD = 0.01
EVAL_EVERY = 500
SEED = 2026
SMOKE = os.environ.get("SMOKE") == "1"  # teste rápido: 64 textos, alvo = rótulo, saída em scratch


def h(t):
    return hashlib.md5(t.encode("utf-8")).hexdigest()


def load(split):
    rows = [json.loads(l) for l in open(DET / f"{split}.jsonl", encoding="utf-8")]
    if SMOKE:
        rows = rows[:64]
        y = np.array([r["label"] for r in rows], dtype=np.float32)
        return rows, y, y.copy(), y.copy()
    caches = [json.loads((DET / f"teacher__{t}.json").read_text()) for t in TEACHERS]
    teach = np.array([np.mean([c[h(r["text"])] for c in caches]) for r in rows], dtype=np.float32)
    y = np.array([r["label"] for r in rows], dtype=np.float32)
    return rows, y, teach, 0.5 * y + 0.5 * teach


def logit(model, kind, enc):
    if kind == "desklib":
        return model(enc["input_ids"], attention_mask=enc["attention_mask"])["logits"].float().view(-1)
    lg = model(**enc).logits.float()
    return lg[:, 1] - lg[:, 0]  # softmax de 2 classes = sigmoide da diferença


def batches(lengths, bs, rnd):
    """Lotes de tamanho parecido (menos padding), em ordem aleatória."""
    idx = list(range(len(lengths)))
    rnd.shuffle(idx)
    out = []
    for s in range(0, len(idx), bs * 50):
        mega = sorted(idx[s : s + bs * 50], key=lambda i: lengths[i])
        out += [mega[k : k + bs] for k in range(0, len(mega), bs)]
    rnd.shuffle(out)
    return out


@torch.inference_mode()
def evaluate(model, kind, enc_va, soft_va, y_va, t_va, device):
    model.eval()
    zs = []
    order = sorted(range(len(enc_va)), key=lambda i: len(enc_va[i]))
    out = np.zeros(len(enc_va), dtype=np.float32)
    for s in range(0, len(order), 32):
        idx = order[s : s + 32]
        enc = pad([enc_va[i] for i in idx], device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            z = logit(model, kind, enc)
        out[idx] = z.float().cpu().numpy()
    model.train()
    p = 1 / (1 + np.exp(-out))
    eps = 1e-6
    loss = float(-np.mean(soft_va * np.log(p + eps) + (1 - soft_va) * np.log(1 - p + eps)))
    from scipy.stats import spearmanr
    return {"loss": round(loss, 5), "auc": round(float(roc_auc_score(y_va, p)), 4),
            "spearman_teachers": round(float(spearmanr(p, t_va).statistic), 4),
            "human_flagged_0.5": round(float((p[y_va == 0] >= 0.5).mean()), 4)}


PAD_ID = 0


def pad(seqs, device):
    n = max(len(s) for s in seqs)
    ids = torch.full((len(seqs), n), PAD_ID, dtype=torch.long)
    mask = torch.zeros((len(seqs), n), dtype=torch.long)
    for i, s in enumerate(seqs):
        ids[i, : len(s)] = torch.tensor(s)
        mask[i, : len(s)] = 1
    return {"input_ids": ids.to(device), "attention_mask": mask.to(device)}


def train(name):
    global PAD_ID
    cfg = CONFIGS[name]
    out_dir = Path(os.environ["SMOKE_DIR"]) / name if SMOKE else BENCH / "models" / f"ft-{name}"
    out_dir.mkdir(parents=True, exist_ok=True)
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    rnd = random.Random(SEED)
    device = "cuda"

    tok = AutoTokenizer.from_pretrained(cfg["repo"])
    PAD_ID = tok.pad_token_id
    if cfg["kind"] == "desklib":
        model = DesklibAIDetectionModel.from_pretrained(cfg["repo"])
    else:
        model = AutoModelForSequenceClassification.from_pretrained(cfg["repo"])
    model.to(device).train()
    if cfg["ckpt"]:
        inner = model.model if cfg["kind"] == "desklib" else model
        inner.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})

    tr, y_tr, t_tr, soft_tr = load("train")
    va, y_va, t_va, soft_va = load("val")
    enc_tr = tok([r["text"] for r in tr], truncation=True, max_length=MAX_LEN)["input_ids"]
    enc_va = tok([r["text"] for r in va], truncation=True, max_length=MAX_LEN)["input_ids"]
    lengths = [len(e) for e in enc_tr]

    steps_per_epoch = math.ceil(len(tr) / cfg["bs"]) // cfg["accum"]
    total = steps_per_epoch * cfg["epochs"]
    if cfg.get("freeze_emb"):
        for n, p in model.named_parameters():
            if "word_embeddings" in n:
                p.requires_grad_(False)
    params = [(n, p) for n, p in model.named_parameters() if p.requires_grad]
    no_decay = ("bias", "LayerNorm.weight", "layernorm", "layer_norm")
    groups = [
        {"params": [p for n, p in params if not any(k in n for k in no_decay)], "weight_decay": WD},
        {"params": [p for n, p in params if any(k in n for k in no_decay)], "weight_decay": 0.0},
    ]
    if cfg.get("adam8"):
        import bitsandbytes as bnb
        opt = bnb.optim.AdamW8bit(groups, lr=cfg["lr"])
    else:
        opt = torch.optim.AdamW(groups, lr=cfg["lr"], fused=True)
    sched = get_linear_schedule_with_warmup(opt, int(WARMUP * total), total)
    bce = torch.nn.BCEWithLogitsLoss()
    log = open(out_dir / "train.log", "a", encoding="utf-8")

    def say(msg):
        print(msg, flush=True)
        log.write(msg + "\n")
        log.flush()

    m0 = evaluate(model, cfg["kind"], enc_va, soft_va, y_va, t_va, device)
    say(f"{name} {cfg['repo']} | treino {len(tr)} val {len(va)} | passos {total} | antes do ajuste: {m0}")
    best, step, t0 = float("inf"), 0, time.time()
    run_loss = []
    for ep in range(cfg["epochs"]):
        bl = batches(lengths, cfg["bs"], rnd)
        for bi, b in enumerate(bl):
            enc = pad([enc_tr[i] for i in b], device)
            target = torch.tensor(soft_tr[b], device=device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                z = logit(model, cfg["kind"], enc)
            loss = bce(z.float(), target) / cfg["accum"]
            loss.backward()
            run_loss.append(loss.item() * cfg["accum"])
            if (bi + 1) % cfg["accum"]:
                continue
            torch.nn.utils.clip_grad_norm_([p for _, p in params], 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % (2 if SMOKE else EVAL_EVERY) == 0 or step == total:
                m = evaluate(model, cfg["kind"], enc_va, soft_va, y_va, t_va, device)
                mark = ""
                if m["loss"] < best:
                    best = m["loss"]
                    model.save_pretrained(out_dir / "best")
                    tok.save_pretrained(out_dir / "best")
                    (out_dir / "best" / "val_metrics.json").write_text(json.dumps({"step": step, **m}, indent=2))
                    mark = " *"
                say(f"ep {ep} passo {step}/{total} perda treino {np.mean(run_loss):.4f} | val {m}{mark} | "
                    f"{(time.time() - t0) / 60:.1f} min")
                run_loss = []
    say(f"fim: melhor perda val {best}")
    del model, opt
    torch.cuda.empty_cache()


if __name__ == "__main__":
    for n in sys.argv[1:]:
        train(n)
