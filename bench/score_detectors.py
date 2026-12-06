"""Benchmark 1, parte 2: detectores neurais nos mesmos conjuntos públicos do gate.

Para cada conjunto e detector, grava P(IA) (ou o score do Binoculars) por texto em
BENCH_DIR/scores/<conjunto>__<detector>.json e a AUC em bench/results/detectors.json.
"""

import json
import os
import sys
from pathlib import Path

from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detectors  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
CACHE = BENCH / "scores"
CACHE.mkdir(parents=True, exist_ok=True)
RESULTS = ROOT / "bench" / "results" / "detectors.json"
SETS = ["detectrlx_general_test", "iberaut_pt_test"]


def cached(set_name, det, texts):
    p = CACHE / f"{set_name}__{det}.json"
    if p.exists():
        return json.loads(p.read_text())
    sc = detectors.score(det, texts)
    p.write_text(json.dumps(sc))
    return sc


if __name__ == "__main__":
    dets = sys.argv[1:] or detectors.ALL
    res = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    for s in SETS:
        rows = [json.loads(l) for l in open(BENCH / "data" / f"{s}.jsonl", encoding="utf-8")]
        y = [r["label"] for r in rows]
        texts = [r["text"] for r in rows]
        for d in dets:
            sc = cached(s, d, texts)
            auc = round(float(roc_auc_score(y, sc)), 4)
            hum = sorted(v for v, l in zip(sc, y) if l == 0)
            fpr = None
            if not d.startswith("binoculars"):
                fpr = round(sum(v >= 0.5 for v in hum) / len(hum), 4)
                tpr = round(sum(v >= 0.5 for v, l in zip(sc, y) if l == 1) / (len(y) - len(hum)), 4)
            else:
                tpr = None
            res.setdefault(s, {})[d] = {"auc": auc, "human_flagged_at_0.5": fpr, "ai_flagged_at_0.5": tpr}
            print(s, d, res[s][d], flush=True)
            RESULTS.write_text(json.dumps(res, indent=2))
