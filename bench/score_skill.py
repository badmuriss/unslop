"""Benchmark 2, placar: compara texto de IA original, reescrita com prompt comum e com o skill.

Condições: original (texto de IA de entrada), naive e unslop, para Claude e Codex, mais o texto
humano pareado como referência. Métricas:
  - gate: aprovação, checagens reprovadas, marcas por 100 palavras, burstiness;
  - detectores independentes: P(IA) média e fatia marcada como IA (>= 0.5); Binoculars médio;
  - fidelidade: fatos novos contra a entrada (U2), números da entrada perdidos, razão de tamanho;
  - custo: segundos por tarefa.

O regime unslop roda o próprio gate durante a revisão, então o placar do gate favorece o skill
por construção. Os detectores são os juízes independentes.
"""

import json
import os
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "bench"))
from unslop_gate import NUMBER_RE, Gate  # noqa: E402

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
RUN = BENCH / "skill_run"
OUT = ROOT / "bench" / "results"
G = Gate()


def nums(t):
    return {re.sub(r"[.,]", "", m.group(0)) for m in NUMBER_RE.finditer(t)}


def load():
    sel = json.load(open(RUN / "selection.json", encoding="utf-8"))
    inputs = {d["input_id"]: d for d in sel["direct"]}
    for l in open(RUN / "drafts.jsonl", encoding="utf-8"):
        d = json.loads(l)
        if d["text"]:
            inputs[d["input_id"]] = d
    rew = [json.loads(l) for l in open(RUN / "rewrites.jsonl", encoding="utf-8")]
    rew = [r for r in rew if r.get("output") and r["input_id"] in inputs]
    return inputs, rew


def main(dets):
    import detectors

    inputs, rew = load()
    items = []  # (condição, input_id, texto, meta)
    for iid, d in inputs.items():
        items.append(("human", iid, d["human"], {}))
        items.append(("original", iid, d["text"], {}))
    for r in rew:
        items.append((f"{r['agent']}·{r['regime']}", r["input_id"], r["output"], r))
    texts = sorted({t for _, _, t, _ in items})
    pos = {t: i for i, t in enumerate(texts)}
    det_scores = {}
    for d in dets:
        cache = RUN / f"det__{d}.json"
        prev = json.loads(cache.read_text()) if cache.exists() else {}
        todo = [t for t in texts if t not in prev]
        if todo:
            for t, s in zip(todo, detectors.score(d, todo)):
                prev[t] = s
            cache.write_text(json.dumps(prev, ensure_ascii=False))
        det_scores[d] = prev

    rows = []
    for cond, iid, text, meta in items:
        src = inputs[iid]["text"] if cond not in ("human", "original") else None
        res = G.analyze(text, lang="pt")  # gate sem fonte, igual para todas as condições
        row = {
            "cond": cond, "input_id": iid, "origin": inputs[iid]["origin"],
            "pass": res["pass"], "failed": len(res["failed_checks"]),
            "failed_checks": res["failed_checks"],
            "score100": res["score"]["per_100_words"], "cv": res["stats"]["burstiness_cv"],
            "words": res["stats"]["words"], "rules": sorted({f["rule"] for f in res["findings"]}),
        }
        if src is not None:
            row["new_facts"] = G.analyze(text, lang="pt", source=src)["checks"]["U2"]["count"]
            n_in = nums(src)
            row["nums_lost"] = len(n_in - nums(text)) / len(n_in) if n_in else 0.0
            row["len_ratio"] = res["stats"]["words"] / max(len(src.split()), 1)
            row["seconds"] = meta.get("seconds")
            if meta.get("tracked"):
                row["ran_gate"] = bool(meta.get("ran_gate"))
        for d in dets:
            row[d] = det_scores[d][text]
        rows.append(row)

    order = ["human", "original", "claude·naive", "claude·unslop", "codex·naive", "codex·unslop"]
    table = {}
    for cond in order:
        rs = [r for r in rows if r["cond"] == cond]
        if not rs:
            continue
        t = {
            "n": len(rs),
            "gate_pass": statistics.mean(r["pass"] for r in rs),
            "failed_checks": statistics.mean(r["failed"] for r in rs),
            "marks_per_100w": statistics.mean(r["score100"] for r in rs),
            "burstiness_cv": statistics.mean(r["cv"] for r in rs),
            "words": statistics.median(r["words"] for r in rs),
        }
        if "new_facts" in rs[0]:
            t["new_facts"] = statistics.mean(r["new_facts"] for r in rs)
            t["new_facts_texts"] = statistics.mean(r["new_facts"] > 0 for r in rs)
            t["nums_lost"] = statistics.mean(r["nums_lost"] for r in rs)
            t["len_ratio"] = statistics.median(r["len_ratio"] for r in rs)
            secs = [r["seconds"] for r in rs if r.get("seconds")]
            t["seconds"] = statistics.median(secs) if secs else None
            tr = [r["ran_gate"] for r in rs if "ran_gate" in r]
            t["ran_gate"] = statistics.mean(tr) if tr else None
            t["ran_gate_n"] = len(tr)
        for d in dets:
            vals = [r[d] for r in rs]
            t[d] = statistics.mean(vals)
            if not d.startswith("binoculars"):
                t[d + "@0.5"] = statistics.mean(v >= 0.5 for v in vals)
        per_check = defaultdict(int)
        for r in rs:
            for c in r["failed_checks"]:
                per_check[c] += 1
        t["check_fail_rate"] = {c: round(v / len(rs), 3) for c, v in sorted(per_check.items())}
        table[cond] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in t.items()}

    # vitórias par a par: unslop contra naive no mesmo texto e agente
    wins = {}
    by = {(r["cond"], r["input_id"]): r for r in rows}
    for agent in ("claude", "codex"):
        for metric in ["failed"] + dets:
            w = l = tie = 0
            for iid in inputs:
                a, b = by.get((f"{agent}·unslop", iid)), by.get((f"{agent}·naive", iid))
                if not a or not b:
                    continue
                if a[metric] < b[metric]:
                    w += 1
                elif a[metric] > b[metric]:
                    l += 1
                else:
                    tie += 1
            a_v = [by[(f"{agent}·unslop", i)][metric] for i in inputs if (f"{agent}·unslop", i) in by and (f"{agent}·naive", i) in by]
            b_v = [by[(f"{agent}·naive", i)][metric] for i in inputs if (f"{agent}·unslop", i) in by and (f"{agent}·naive", i) in by]
            try:
                from scipy.stats import wilcoxon

                pval = float(wilcoxon(a_v, b_v).pvalue)
            except (ImportError, ValueError):
                pval = None
            wins[f"{agent}:{metric}"] = {"unslop_better": w, "naive_better": l, "tie": tie, "wilcoxon_p": pval}
    out = {"conditions": table, "unslop_vs_naive": wins, "detectors": dets,
           "n_inputs": len(inputs), "n_rewrites": len(rew)}
    (OUT / "skill.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT / "skill_rows.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps({k: v for k, v in r.items()}, ensure_ascii=False) + "\n")
    for cond, t in table.items():
        print(cond, {k: v for k, v in t.items() if k != "check_fail_rate"})
        print("   checagens:", t["check_fail_rate"])
    print(json.dumps(wins, indent=1))


if __name__ == "__main__":
    import detectors as _d

    main(sys.argv[1:] or _d.ALL)
