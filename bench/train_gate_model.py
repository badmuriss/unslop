"""Treina a camada linear do gate (scripts/ai_model.json).

Regressão logística sobre as features que o próprio gate calcula (palavras, pares de palavras,
ritmo, pontuação e contagem de regras), com alvo suave: metade o rótulo verdadeiro, metade a média
de P(IA) dos detectores professores (desklib, Fakespot, tropa-mini). O resultado imita os
detectores famosos sem depender deles: a inferência é uma soma ponderada, em Python e em JS.

Etapas: features (cache em BENCH_DIR/detector/gate_features.jsonl), fit, export.
Uso: python bench/train_gate_model.py features fit
"""

import hashlib
import json
import math
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from unslop_gate import Gate  # noqa: E402

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
DET = BENCH / "detector"
FEAT = DET / "gate_features.jsonl"
TEACHERS = ["fakespot-roberta", "desklib-v1.01", "tropa-mini"]
MIN_DF = 30
LABELS = {
    "s:sent_mean": "frases longas em média", "s:sent_cv": "variação no tamanho das frases",
    "s:word_len": "palavras longas em média", "s:long_words": "muitas palavras de 10+ letras",
    "s:ttr": "variedade de vocabulário", "p:comma": "vírgulas", "p:semicolon": "ponto e vírgula",
    "p:colon": "dois-pontos", "p:paren": "parênteses", "p:quote": "aspas", "p:dash": "travessões",
    "p:question": "perguntas", "p:exclam": "exclamações", "p:number": "números",
    "r:gerund_tail": "gerúndio de arremate",
    "r:crutch": "vocabulário-muleta",
    "r:low_burstiness": "frases do mesmo tamanho",
    "r:neg_parallel": "paralelismo negativo",
    "r:mixed_quotes": "aspas misturadas",
    "r:inflated": "importância inflada",
    "r:redundant_explainer": "explicação redundante",
    "r:travessao": "travessão",
    "r:callcenter_gerund": "gerúndio de call center",
    "r:vague_attribution": "atribuição vaga",
    "r:ceremonial_opening": "abertura cerimonial",
    "r:generic_closing": "fecho genérico",
    "r:empty_cliche": "clichê vazio",
    "r:reveal_colon": "revelação com dois-pontos",
    "r:hedge": "rodeio",
    "r:copula_avoidance": "fuga do verbo ser",
    "r:bureaucratic_passive": "passiva burocrática",
    "r:corporate_translation": "tradução corporativa",
    "r:adjective_triad": "tríade de adjetivos",
    "r:closing_question": "pergunta no fecho",
    "r:short_run": "sequência de frases curtas",
    "r:dictionary_opening": "abertura de dicionário",
    "r:invisible_unicode": "Unicode invisível",
}
_G = None


def h(t):
    return hashlib.md5(t.encode("utf-8")).hexdigest()


def _init():
    global _G
    _G = Gate(ai_model={})
    _G.ai_model = None


def _feat(t):
    res = _G.analyze(t, lang="pt", ai_all_features=True)
    return h(t), res["ai"]["features"], res["ai"]["words"]


def texts_of(paths):
    out = {}
    for p in paths:
        for line in open(p, encoding="utf-8"):
            d = json.loads(line)
            if d.get("lang", "pt") == "pt":  # a camada linear é só para português
                out[h(d["text"])] = d["text"]
    return out


def features():
    # só treino e validação; os testes do protocolo não passam por aqui
    texts = texts_of([DET / "train.jsonl", DET / "val.jsonl"])
    done = set()
    if FEAT.exists():
        for line in open(FEAT, encoding="utf-8"):
            done.add(json.loads(line)["h"])
    todo = [t for k, t in texts.items() if k not in done]
    print("features a calcular:", len(todo), "de", len(texts), flush=True)
    with Pool(8, initializer=_init) as pool, open(FEAT, "a", encoding="utf-8") as fh:
        for k, (hh, f, n) in enumerate(pool.imap_unordered(_feat, todo, chunksize=64)):
            fh.write(json.dumps({"h": hh, "n": n, "f": f}, ensure_ascii=False) + "\n")
            if k % 5000 == 0:
                print(" ", k, flush=True)


def load_feats():
    out = {}
    for line in open(FEAT, encoding="utf-8"):
        d = json.loads(line)
        out[d["h"]] = d["f"]
    return out


def teacher_mean(keys):
    caches = [json.loads((DET / f"teacher__{t}.json").read_text()) for t in TEACHERS]
    return np.array([np.mean([c[k] for c in caches]) for k in keys])


def fit():
    from scipy import sparse
    from scipy.stats import spearmanr
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score

    feats = load_feats()
    tr = [r for r in map(json.loads, open(DET / "train.jsonl", encoding="utf-8")) if r.get("lang", "pt") == "pt"]
    va = [r for r in map(json.loads, open(DET / "val.jsonl", encoding="utf-8")) if r.get("lang", "pt") == "pt"]
    tr_k = [h(r["text"]) for r in tr]
    va_k = [h(r["text"]) for r in va]
    # vocabulário: features com frequência de documento >= MIN_DF no treino
    df = {}
    for k in tr_k:
        for name in feats[k]:
            df[name] = df.get(name, 0) + 1
    names = sorted(n for n, c in df.items() if c >= MIN_DF or not n.startswith("w:"))
    idx = {n: i for i, n in enumerate(names)}
    print("features candidatas:", len(names), flush=True)

    def mat(keys):
        rows, cols, vals = [], [], []
        for r, k in enumerate(keys):
            for name, v in feats[k].items():
                j = idx.get(name)
                if j is not None:
                    rows.append(r)
                    cols.append(j)
                    vals.append(v)
        return sparse.csr_matrix((vals, (rows, cols)), shape=(len(keys), len(names)))

    Xtr, Xva = mat(tr_k), mat(va_k)
    # teto por feature: percentil 99,5 dos valores não nulos; escala = teto
    clip = np.ones(len(names))
    Xc = Xtr.tocsc()
    for j in range(len(names)):
        col = Xc.data[Xc.indptr[j] : Xc.indptr[j + 1]]
        if len(col):
            clip[j] = max(float(np.percentile(col, 99.5)), 1e-6)

    def prep(X):
        X = X.tocsr(copy=True)
        X.data = np.minimum(X.data, clip[X.indices]) / clip[X.indices]
        return X

    Ptr, Pva = prep(Xtr), prep(Xva)
    y_tr = np.array([r["label"] for r in tr])
    y_va = np.array([r["label"] for r in va])
    t_tr, t_va = teacher_mean(tr_k), teacher_mean(va_k)
    soft = 0.5 * y_tr + 0.5 * t_tr
    X2 = sparse.vstack([Ptr, Ptr]).tocsr()
    y2 = np.r_[np.ones(len(tr)), np.zeros(len(tr))]
    w2 = np.r_[soft, 1 - soft]
    # 1) seleção com L1
    best = None
    for C in (0.05, 0.1, 0.2):
        sel = LogisticRegression(penalty="l1", solver="liblinear", C=C, max_iter=2000)
        sel.fit(X2, y2, sample_weight=w2)
        nz = np.flatnonzero(sel.coef_[0])
        p = sel.predict_proba(Pva)[:, 1]
        auc, rho = roc_auc_score(y_va, p), spearmanr(p, t_va).statistic
        print(f"L1 C={C}: {len(nz)} features, AUC val {auc:.4f}, Spearman com professores {rho:.4f}", flush=True)
        if len(nz) <= 2500 and (best is None or auc + rho > best[0]):
            best = (auc + rho, C, nz)
    _, C, keep = best
    # 2) ajuste L2 só nas escolhidas
    final = LogisticRegression(C=1.0, max_iter=3000)
    final.fit(X2[:, keep], y2, sample_weight=w2)
    p_va = final.predict_proba(Pva[:, keep])[:, 1]
    p_hum = np.sort(p_va[y_va == 0])
    bands = {"media": float(p_hum[int(0.90 * len(p_hum))]), "alta": float(p_hum[int(0.98 * len(p_hum))])}
    w = final.coef_[0]
    feats_out = []
    for j, wj in sorted(zip(keep, w), key=lambda t: names[t[0]]):
        if abs(wj) < 1e-6:
            continue
        feats_out.append([names[j], float(wj / clip[j]), float(clip[j])])
    model = {
        "version": "1",
        "lang": "pt",
        "about": "Camada linear do unslop_gate. Imita a média de três detectores do Hugging Face "
                 "(desklib/ai-text-detector-v1.01, fakespot-ai/roberta-base-ai-text-detection-v1, "
                 "wasitaigeneratedcom/tropa-mini-ai-text-detector) e os rótulos verdadeiros. "
                 "Treino: bench/train_gate_model.py.",
        "min_words": 40,
        "bias": float(final.intercept_[0]),
        "bands": {k: round(v, 4) for k, v in bands.items()},
        "labels": LABELS,
        "features": feats_out,
        "metrics": {"val_auc": round(float(roc_auc_score(y_va, p_va)), 4),
                    "val_spearman_teachers": round(float(spearmanr(p_va, t_va).statistic), 4),
                    "l1_C": C, "n_features": len(feats_out)},
    }
    out = ROOT / "scripts" / "ai_model.json"
    out.write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("modelo:", model["metrics"], "bandas", model["bands"], f"{out.stat().st_size // 1024} KB", flush=True)


if __name__ == "__main__":
    for stage in sys.argv[1:]:
        {"features": features, "fit": fit}[stage]()
