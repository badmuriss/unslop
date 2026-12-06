"""Avaliação única do protocolo (bench/PROTOCOL.md) com os modelos congelados.

Limiares saem da validação (nota que marca 5% dos humanos da validação, por língua) e são
aplicados sem ajuste nos testes. Grava bench/results/external.json com o SHA-256 de cada modelo
treinado aqui e a revisão de cada modelo do Hub, e acrescenta a rodada em external_history.jsonl.

Uso: python bench/eval_external.py                     (primeira rodada)
     python bench/eval_external.py --new-version "motivo"  (rodada nova depois de mudar algo)
"""

import hashlib
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(ROOT / "scripts"))
import detectors  # noqa: E402
from unslop_gate import Gate  # noqa: E402

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
CACHE = BENCH / "scores"
RES = ROOT / "bench" / "results"
EXTERNAL = {"iberaut_pt_test": "pt", "samambas_pt_test": "pt", "coling_en_test": "en"}
IN_DIST = {"detectrlx_general_test": "pt", "detectrlx_polishing_test": "pt",
           "detectrlx_zero_width_insertion_test": "pt", "detectrlx_en_test": "en"}
TEACHERS = ["desklib-v1.01", "fakespot-roberta", "tropa-mini"]
HELD_OUT = ["vanguard-modernbert", "tabularis-modernbert", "binoculars-qwen2.5-1.5b"]
TRAINED = ["unslop-ft-base", "unslop-ft-large"]
GATE = ["gate-checks", "gate-linear"]
FLAG_RATE = 0.05
_G = None


def sha256(p):
    hh = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            hh.update(chunk)
    return hh.hexdigest()


def model_ids():
    from huggingface_hub import HfApi
    api = HfApi()
    out = {"gate-linear": sha256(ROOT / "scripts" / "ai_model.json"),
           "gate-rules": sha256(ROOT / "scripts" / "rules.json")}
    for d in TRAINED:
        p = detectors.LOCAL[d][0] / "model.safetensors"
        out[d] = sha256(p) if p.exists() else None
    for d in TEACHERS + HELD_OUT[:2]:
        out[d] = f"{detectors.HUB[d][0]}@{api.model_info(detectors.HUB[d][0]).sha}"
    out[HELD_OUT[2]] = " + ".join(f"{r}@{api.model_info(r).sha}" for r in detectors.BINOCULARS)
    return out


def _init():
    global _G
    m = json.loads((ROOT / "scripts" / "ai_model.json").read_text(encoding="utf-8"))
    _G = Gate(ai_model={**m, "min_words": 1})  # na avaliação, nota até para texto curto


def _gate(args):
    text, lang = args
    r = _G.analyze(text, lang=lang)
    ai = r["ai"]["score"] if r.get("ai") else None
    return len(r["failed_checks"]), ai


def load(name):
    if name == "val":
        return [json.loads(l) for l in open(BENCH / "detector" / "val.jsonl", encoding="utf-8")]
    return [json.loads(l) for l in open(BENCH / "data" / f"{name}.jsonl", encoding="utf-8")]


def scores(set_name, rows, model, ids):
    tag = f"@{ids[model][:8]}" if model in TRAINED else ""
    p = CACHE / f"{set_name}__{model}{tag}.json"
    if p.exists():
        return np.array(json.loads(p.read_text()), dtype=float)
    texts = [r["text"] for r in rows]
    if model.startswith("gate"):
        langs = [r.get("lang") or ("en" if set_name in ("coling_en_test", "detectrlx_en_test") else "pt") for r in rows]
        with Pool(8, initializer=_init) as pool:
            out = pool.map(_gate, list(zip(texts, langs)), chunksize=32)
        for name, k in (("gate-checks", 0), ("gate-linear", 1)):
            vals = [o[k] if o[k] is not None else float("nan") for o in out]
            (CACHE / f"{set_name}__{name}.json").write_text(json.dumps(vals))
        return np.array(json.loads(p.read_text()), dtype=float)
    sc = detectors.score(model, texts)
    p.write_text(json.dumps(sc))
    return np.array(sc, dtype=float)


def metrics(y, s, thr):
    ok = ~np.isnan(s)
    y, s = y[ok], s[ok]
    out = {"n": int(len(y)), "auc": round(float(roc_auc_score(y, s)), 4)}
    if thr is not None:
        out["detected_at_val_thr"] = round(float((s[y == 1] > thr).mean()), 4)
        out["humans_flagged_at_val_thr"] = round(float((s[y == 0] > thr).mean()), 4)
    return out


def main():
    hist = RES / "external_history.jsonl"
    reason = None
    if "--new-version" in sys.argv:
        reason = sys.argv[sys.argv.index("--new-version") + 1]
    elif (RES / "external.json").exists():
        raise SystemExit("external.json já existe: o protocolo permite uma rodada por versão. Use --new-version.")
    ids = model_ids()
    models = GATE + TEACHERS + HELD_OUT + TRAINED
    val = load("val")
    thr = {}
    for m in models:
        if m.startswith("binoculars"):
            thr[m] = {}
            continue
        s = scores("detector_val", val, m, ids)
        thr[m] = {}
        for lang in ("pt", "en"):
            hum = np.array([v for v, r in zip(s, val) if r["label"] == 0 and r["lang"] == lang and not np.isnan(v)])
            if len(hum):
                thr[m][lang] = float(np.quantile(hum, 1 - FLAG_RATE))
    res = {"protocol_sha256": sha256(ROOT / "bench" / "PROTOCOL.md"), "date": time.strftime("%Y-%m-%d %H:%M"),
           "reason": reason or "primeira rodada", "models": ids, "thresholds": thr, "external": {}, "in_distribution": {}}
    for group, sets in (("external", EXTERNAL), ("in_distribution", IN_DIST)):
        for set_name, lang in sets.items():
            rows = load(set_name)
            y = np.array([r["label"] for r in rows])
            for m in models:
                if m == "gate-linear" and lang != "pt":
                    continue
                if m.startswith("binoculars") and group == "in_distribution" and set_name != "detectrlx_general_test":
                    continue  # caro, e o que interessa do Binoculars está nos externos
                s = scores(set_name, rows, m, ids)
                r = metrics(y, s, thr[m].get(lang))
                if set_name in ("samambas_pt_test", "coling_en_test"):
                    by = {}
                    srcs = sorted({str(x["model"]) for x in rows if x["label"] == 1})
                    for src in srcs:
                        keep = np.array([x["label"] == 0 or str(x["model"]) == src for x in rows])
                        if (y[keep] == 1).sum() >= 100:
                            by[src] = round(float(roc_auc_score(y[keep], np.nan_to_num(s[keep], nan=0.0))), 4)
                    r["auc_by_ai_source"] = by
                res[group].setdefault(set_name, {})[m] = r
                print(group, set_name, m, r, flush=True)
    (RES / "external.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    with open(hist, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(res, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
