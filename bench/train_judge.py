"""Treina o juiz PT: BERTimbau-base no split de treino do DetectRL-X PT (general + polishing).

É um juiz independente do gate para o benchmark do skill. Os 38 textos de IA reescritos no
benchmark vêm do split de teste, que o juiz nunca vê. Validação: 10% dos pares de treino,
separados por par.
"""

import json
import os
import random
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import roc_auc_score
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
OUT = BENCH / "judge" / "bertimbau-detectrlx-pt"
BASE = "neuralmind/bert-base-portuguese-cased"
random.seed(7)
torch.manual_seed(7)


def load(name):
    return [json.loads(l) for l in open(BENCH / "data" / f"{name}.jsonl", encoding="utf-8")]


def main(epochs=2, lr=2e-5, bs=16, max_len=512):
    rows = load("detectrlx_general_train") + load("detectrlx_polishing_train")
    pair_ids = sorted({r["pair_id"] for r in rows})
    random.shuffle(pair_ids)
    val_ids = set(pair_ids[: len(pair_ids) // 10])
    train = [r for r in rows if r["pair_id"] not in val_ids]
    val = [r for r in rows if r["pair_id"] in val_ids]
    tok = AutoTokenizer.from_pretrained(BASE)
    model = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=2).cuda()

    def collate(batch):
        enc = tok([b["text"] for b in batch], truncation=True, max_length=max_len, padding=True, return_tensors="pt")
        enc["labels"] = torch.tensor([b["label"] for b in batch])
        return enc

    dl = DataLoader(train, batch_size=bs, shuffle=True, collate_fn=collate)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    steps = epochs * len(dl)
    sch = get_linear_schedule_with_warmup(opt, int(0.06 * steps), steps)
    for ep in range(epochs):
        model.train()
        for k, batch in enumerate(dl):
            batch = {kk: v.cuda() for kk, v in batch.items()}
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss = model(**batch).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sch.step()
            opt.zero_grad()
            if k % 100 == 0:
                print(f"época {ep} passo {k}/{len(dl)} loss {loss.item():.4f}", flush=True)
        model.eval()
        probs = []
        with torch.inference_mode():
            for i in range(0, len(val), 32):
                b = collate(val[i : i + 32])
                b.pop("labels")
                b = {kk: v.cuda() for kk, v in b.items()}
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    lg = model(**b).logits.float()
                probs += torch.softmax(lg, -1)[:, 1].tolist()
        print(f"época {ep}: AUC validação {roc_auc_score([r['label'] for r in val], probs):.4f}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(OUT)
    tok.save_pretrained(OUT)
    json.dump({"base": BASE, "train_texts": len(train), "val_texts": len(val), "epochs": epochs, "lr": lr,
               "max_len": max_len, "data": ["detectrlx_general_train", "detectrlx_polishing_train"]},
              open(OUT / "train_meta.json", "w"), indent=1)


if __name__ == "__main__":
    main()
