"""Gera as tabelas de benchmark e as grava no README entre marcadores.

Marcadores: <!-- bench:b1 --> ... <!-- /bench:b1 --> e <!-- bench:b2 --> ... <!-- /bench:b2 -->.
Também grava bench/results/RESULTS.md com as tabelas completas.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "bench" / "results"
MIN_AUC = 0.65  # detector entra no placar do B2 só se separa humano de IA em PT no B1

DET_LABEL = {
    "desklib-v1.01": "desklib v1.01",
    "fakespot-roberta": "Fakespot RoBERTa",
    "hello-simpleai-roberta": "Hello-SimpleAI RoBERTa",
    "aicodexlab-modernbert": "AICodexLab ModernBERT",
    "oxidane-tmr": "Oxidane TMR",
    "binoculars-qwen2.5-1.5b": "Binoculars (Qwen2.5-1.5B)",
    "judge-pt": "BERTimbau judge (trained here)",
}
COND_LABEL = {
    "human": "Human original",
    "original": "AI original",
    "claude·naive": "Claude, naive prompt",
    "claude·unslop": "Claude + unslop",
    "codex·naive": "Codex, naive prompt",
    "codex·unslop": "Codex + unslop",
}


def pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def f3(x):
    return "n/a" if x is None else f"{x:.3f}"


def load(name):
    p = RES / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def b1():
    g = {k: load(f"gate_{k}.json") for k in ("detectrlx_general_test", "detectrlx_polishing_test",
                                             "detectrlx_zero_width_insertion_test", "iberaut_pt_test")}
    d = load("detectors.json") or {}
    drx, ib = g["detectrlx_general_test"], g["iberaut_pt_test"]
    lines = [
        "| Detector | DetectRL-X PT, AUC | IberAuTexTification PT, AUC | Human texts flagged (DetectRL-X) |",
        "| --- | --- | --- | --- |",
        f"| **unslop gate**, failed checks | **{f3(drx['auc']['failed_checks'])}** | {f3(ib['auc']['failed_checks'])} | {pct(drx['fail_rate']['human'])} fail the gate |",
        f"| **unslop gate**, marks per 100 words | {f3(drx['auc']['gate_score'])} | {f3(ib['auc']['gate_score'])} | |",
        f"| sentence-length burstiness alone | {f3(drx['auc']['inv_burstiness'])} | {f3(ib['auc']['inv_burstiness'])} | |",
    ]
    for det, label in DET_LABEL.items():
        a = d.get("detectrlx_general_test", {}).get(det)
        b = d.get("iberaut_pt_test", {}).get(det)
        if not a:
            continue
        flag = pct(a["human_flagged_at_0.5"]) if a.get("human_flagged_at_0.5") is not None else "n/a (score, no threshold)"
        lines.append(f"| {label} | {f3(a['auc'])} | {f3(b['auc'] if b else None)} | {flag} |")
    t1 = "\n".join(lines)

    lines = ["| DetectRL-X PT variant | Gate AUC (failed checks) | Pairwise accuracy | AI texts that fail | Human texts that fail |",
             "| --- | --- | --- | --- | --- |"]
    names = {"detectrlx_general_test": "general", "detectrlx_polishing_test": "polishing",
             "detectrlx_zero_width_insertion_test": "zero-width insertion"}
    for k, label in names.items():
        x = g[k]
        lines.append(f"| {label} | {f3(x['auc']['failed_checks'])} | {pct(x['pairwise_accuracy'])} | "
                     f"{pct(x['fail_rate']['ai'])} | {pct(x['fail_rate']['human'])} |")
    t2 = "\n".join(lines)

    prev = drx["rule_prevalence"]
    top = sorted(prev.items(), key=lambda kv: kv[1]["ai"] - kv[1]["human"], reverse=True)
    lines = ["| Rule | Check | In human texts | In AI texts |", "| --- | --- | --- | --- |"]
    rule_check = _rule_checks()
    for r, v in top[:8]:
        lines.append(f"| `{r}` | {rule_check.get(r) or 'score only'} | {pct(v['human'])} | {pct(v['ai'])} |")
    worst = [kv for kv in top if kv[1]["human"] > kv[1]["ai"]]
    for r, v in sorted(worst, key=lambda kv: kv[1]["human"] - kv[1]["ai"], reverse=True)[:3]:
        lines.append(f"| `{r}` (fires more on humans) | {rule_check.get(r) or 'score only'} | {pct(v['human'])} | {pct(v['ai'])} |")
    t3 = "\n".join(lines) + ("\n\nIn human texts, `invisible_unicode` is nearly always a no-break space or a soft hyphen "
                             "copied from the web. Those come back as low-severity warnings and do not fail P6.")
    return t1, t2, t3, d


def _rule_checks():
    rules = json.loads((ROOT / "scripts" / "rules.json").read_text(encoding="utf-8"))
    m = {r["id"]: (r.get("check") or "") for r in rules["rules"]}
    m.update({"travessao": "P1", "low_burstiness": "U6", "short_run": "U6", "invisible_unicode": "P6",
              "homoglyph": "P6", "adjective_triad": "U4", "closing_question": "P4"})
    return m


def b2(det_b1):
    s = load("skill.json")
    if not s:
        return None, []
    good = [k for k in s["detectors"]
            if (det_b1.get("detectrlx_general_test", {}).get(k, {}).get("auc") or 0) >= MIN_AUC]
    dropped = [k for k in s["detectors"] if k not in good]
    conds = [(c, l) for c, l in COND_LABEL.items() if c in s["conditions"]]

    def name(c, l):
        return f"**{l}**" if "unslop" in c else l

    head = ["Text"] + [DET_LABEL[k] + (", ratio (lower reads as AI)" if k.startswith("binoculars") else ", P(AI)")
                       for k in good]
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    for c, l in conds:
        t = s["conditions"][c]
        row = [name(c, l)]
        for k in good:
            row.append(f"{-t[k]:.3f}" if k.startswith("binoculars") else f"{t[k]:.2f} ({pct(t[k + '@0.5'])} flagged)")
        lines.append("| " + " | ".join(row) + " |")
    det_table = "\n".join(lines)

    head = ["Text", "Passes the gate", "Failed checks", "Texts with a new name or number", "Input numbers lost",
            "Length vs input", "Ran the gate", "Seconds per run"]
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    for c, l in conds:
        t = s["conditions"][c]
        rew = "new_facts" in t
        lines.append("| " + " | ".join([
            name(c, l), pct(t["gate_pass"]), f"{t['failed_checks']:.2f}",
            pct(t["new_facts_texts"]) if rew else "",
            pct(t["nums_lost"]) if rew else "",
            f"{t['len_ratio']:.2f}" if rew else "",
            pct(t["ran_gate"]) if "unslop" in c and t.get("ran_gate") is not None else "",
            f"{t['seconds']:.0f}" if t.get("seconds") else "",
        ]) + " |")
    gate_table = "\n".join(lines)

    w = s["unslop_vs_naive"]
    wl = ["| Agent | Judge | Skill better | Plain prompt better | Tie | Wilcoxon p |", "| --- | --- | --- | --- | --- | --- |"]
    for agent in ("claude", "codex"):
        for k in good + ["failed"]:
            x = w.get(f"{agent}:{k}")
            if x:
                judge = "gate, failed checks" if k == "failed" else DET_LABEL[k]
                p = x.get("wilcoxon_p")
                ps = "n/a" if p is None else ("< 0.001" if p < 0.001 else f"{p:.3f}")
                wl.append(f"| {agent.capitalize()} | {judge} | {x['unslop_better']} | {x['naive_better']} | {x['tie']} | {ps} |")
    body = (det_table + "\n\n" + gate_table + "\n\nHead to head on the same input (98 pairs per agent):\n\n" + "\n".join(wl))
    return body, dropped


B3_MODELS = [
    ("unslop-ft-large", "**unslop-detector-large** (desklib, fine-tuned here)"),
    ("unslop-ft-base", "**unslop-detector-base** (Fakespot, fine-tuned here)"),
    ("gate-linear", "**unslop gate**, AI-style score (linear, trained here)"),
    ("gate-checks", "**unslop gate**, failed checks (rules, not trained)"),
    ("tropa-mini", "tropa-mini (teacher)"),
    ("desklib-v1.01", "desklib v1.01 (teacher, start of -large)"),
    ("fakespot-roberta", "Fakespot RoBERTa (teacher, start of -base)"),
    ("vanguard-modernbert", "vanguard ModernBERT (no role in training)"),
    ("tabularis-modernbert", "tabularis ModernBERT (no role in training)"),
    ("binoculars-qwen2.5-1.5b", "Binoculars, Qwen2.5-1.5B (no role in training)"),
]
B3_BY_SOURCE = {"unslop-ft-large": "unslop-detector-large", "unslop-ft-base": "unslop-detector-base",
                "gate-linear": "gate AI-style score", "desklib-v1.01": "desklib v1.01", "fakespot-roberta": "Fakespot",
                "vanguard-modernbert": "vanguard"}
B3_SETS = [("external", "iberaut_pt_test", "IberAuTexTification PT"), ("external", "samambas_pt_test", "Samambas PT"),
           ("external", "coling_en_test", "COLING 2025 EN"), ("in_distribution", "detectrlx_general_test", "DetectRL-X PT *")]


def b3():
    r = load("external.json")
    if not r:
        return None
    head = "| Model | " + " | ".join(lab for _, _, lab in B3_SETS) + " |"
    lines = [head, "|" + " --- |" * (len(B3_SETS) + 1)]
    best = {}
    for g, s, _ in B3_SETS:
        vals = [m["auc"] for m in r[g].get(s, {}).values()]
        best[s] = max(vals) if vals else None
    for key, label in B3_MODELS:
        cells = []
        for g, s, _ in B3_SETS:
            x = r[g].get(s, {}).get(key)
            if not x:
                cells.append("n/a")
                continue
            auc = f"{x['auc']:.3f}"
            flag = x.get("humans_flagged_at_val_thr")
            cell = f"**{auc}**" if x["auc"] == best[s] else auc
            if flag is not None:
                cell += f" ({pct(flag)})"
            cells.append(cell)
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    note = ("\n\nAUC, with the share of human texts flagged at the threshold fixed on validation in brackets "
            "(the target was 5%). Binoculars did not run on validation, so it has no threshold. "
            "\\* Same source as the training data, shown for reference only.")
    sam = r["external"].get("samambas_pt_test", {})
    keys = [k for k in B3_BY_SOURCE if k in sam]
    by = ["| Samambas PT, AUC by AI source | " + " | ".join(B3_BY_SOURCE[k] for k in keys) + " |",
          "|" + " --- |" * (1 + len(keys))]
    srcs = sorted({src for k in keys for src in sam[k].get("auc_by_ai_source", {})})
    for src in srcs:
        vals = [sam[k]["auc_by_ai_source"].get(src) for k in keys]
        top = max(v for v in vals if v is not None)
        by.append(f"| {src} | " + " | ".join("n/a" if v is None else (f"**{v:.3f}**" if v == top else f"{v:.3f}") for v in vals) + " |")
    return "\n".join(lines) + note + "\n\n" + "\n".join(by)


def put(readme, tag, body):
    pat = re.compile(rf"<!-- bench:{tag} -->.*?<!-- /bench:{tag} -->", re.S)
    if not pat.search(readme):
        raise SystemExit(f"marcador bench:{tag} não encontrado no README")
    return pat.sub(lambda m: f"<!-- bench:{tag} -->\n{body}\n<!-- /bench:{tag} -->", readme)


if __name__ == "__main__":
    t1, t2, t3, det = b1()
    t4, dropped = b2(det)
    full = ["# Benchmark results", "", "## Gate and detectors", "", t1, "", t2, "", t3]
    if t4:
        full += ["", "## The skill as an editor", "", t4]
        if dropped:
            full += ["", "Left out of the table because they do not separate human from AI Portuguese "
                     f"(AUC below {MIN_AUC} in the first benchmark): " + ", ".join(DET_LABEL[k] for k in dropped) + "."]
    t5 = b3()
    if t5:
        full += ["", "## Detectors trained here, on held-out sets", "", t5]
    (RES / "RESULTS.md").write_text("\n".join(full) + "\n", encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if "<!-- bench:b1 -->" in readme:
        readme = put(readme, "b1", t1 + "\n\n" + t2 + "\n\n" + t3)
    if t4 and "<!-- bench:b2 -->" in readme:
        readme = put(readme, "b2", t4)
    if t5 and "<!-- bench:b3 -->" in readme:
        readme = put(readme, "b3", t5)
    (ROOT / "README.md").write_text(readme, encoding="utf-8")
    print((RES / "RESULTS.md").read_text(encoding="utf-8"))
