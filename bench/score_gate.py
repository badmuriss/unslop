"""Benchmark 1: o gate do unslop como detector zero-shot em benchmarks públicos.

Para cada conjunto em BENCH_DIR/data, roda o gate em todos os textos e mede:
  - ROC-AUC do score do gate (marcas ponderadas por 100 palavras) e de cada feature;
  - acurácia par a par quando o conjunto é pareado (mesmo tema, humano x IA);
  - taxa de reprovação no gate por rótulo (falso positivo = humano reprovado);
  - prevalência de cada regra em texto humano e em texto de IA.

Saída: bench/results/gate_<conjunto>.json e um resumo em stdout.
"""

import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from unslop_gate import Gate  # noqa: E402

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
RESULTS = ROOT / "bench" / "results"
RESULTS.mkdir(parents=True, exist_ok=True)
GATE = Gate()

SETS = {
    "detectrlx_general_test": "DetectRL-X PT, general (test)",
    "detectrlx_polishing_test": "DetectRL-X PT, polishing (test)",
    "detectrlx_zero_width_insertion_test": "DetectRL-X PT, zero-width insertion (test)",
    "iberaut_pt_test": "IberAuTexTification PT (subtask 1 test)",
}


def features(res):
    st = res["stats"]
    return {
        "gate_score": res["score"]["per_100_words"],
        "failed_checks": len(res["failed_checks"]),
        "inv_burstiness": -st["burstiness_cv"],
        "dashes_per_100w": st["dashes"] * 100 / max(st["words"], 1),
        "p6_unicode": 1.0 if res["checks"]["P6"]["status"] == "fail" else 0.0,
    }


def auc(y, x):
    if len(set(y)) < 2 or len(set(x)) < 2:
        return 0.5
    return round(float(roc_auc_score(y, x)), 4)


def run(name):
    rows = [json.loads(l) for l in open(BENCH / "data" / f"{name}.jsonl", encoding="utf-8")]
    y, feats, fails = [], defaultdict(list), {0: 0, 1: 0}
    rule_hits = {0: Counter(), 1: Counter()}
    n = Counter()
    by_pair = defaultdict(dict)
    by_model = defaultdict(list)
    for r in rows:
        res = GATE.analyze(r["text"], lang="pt")
        f = features(res)
        lab = r["label"]
        y.append(lab)
        n[lab] += 1
        for k, v in f.items():
            feats[k].append(v)
        fails[lab] += 0 if res["pass"] else 1
        for rule in {x["rule"] for x in res["findings"]}:
            rule_hits[lab][rule] += 1
        if "pair_id" in r:
            by_pair[r["pair_id"]][lab] = f["gate_score"]
        by_model[r["model"]].append(f["gate_score"])
    pairs = [p for p in by_pair.values() if 0 in p and 1 in p]
    pair_acc = (
        round(sum(1.0 if p[1] > p[0] else 0.5 if p[1] == p[0] else 0.0 for p in pairs) / len(pairs), 4)
        if pairs else None
    )
    human_scores = by_model.get("human", [])
    per_model = {}
    for m, sc in by_model.items():
        if m == "human":
            continue
        per_model[m] = auc([0] * len(human_scores) + [1] * len(sc), human_scores + sc)
    rules = sorted(set(rule_hits[0]) | set(rule_hits[1]))
    prevalence = {
        r: {"human": round(rule_hits[0][r] / max(n[0], 1), 4), "ai": round(rule_hits[1][r] / max(n[1], 1), 4)}
        for r in rules
    }
    out = {
        "set": name,
        "label": SETS.get(name, name),
        "n_human": n[0],
        "n_ai": n[1],
        "auc": {k: auc(y, v) for k, v in feats.items()},
        "pairwise_accuracy": pair_acc,
        "fail_rate": {"human": round(fails[0] / max(n[0], 1), 4), "ai": round(fails[1] / max(n[1], 1), 4)},
        "auc_by_model": per_model,
        "rule_prevalence": dict(sorted(prevalence.items(), key=lambda kv: kv[1]["ai"] - kv[1]["human"], reverse=True)),
    }
    (RESULTS / f"gate_{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    for name in sys.argv[1:] or SETS:
        o = run(name)
        print(f"\n== {o['label']}  (humano {o['n_human']}, IA {o['n_ai']})")
        print("  AUC:", o["auc"], " par a par:", o["pairwise_accuracy"])
        print("  reprovação no gate:", o["fail_rate"], " AUC por modelo:", o["auc_by_model"])
        top = list(o["rule_prevalence"].items())
        print("  regras mais típicas de IA:", [(k, v["human"], v["ai"]) for k, v in top[:8]])
        print("  regras mais típicas de humano:", [(k, v["human"], v["ai"]) for k, v in top[-5:]])
