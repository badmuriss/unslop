"""Benchmark 2: o skill unslop deixa texto de IA mais humano do que um prompt comum?

Etapas (cada uma retoma de onde parou):
  select   escolhe 30 pares do DetectRL-X PT (test) para sparks e 40 textos de IA para reescrita
  sparks   Claude resume cada texto humano em um spark de 10 a 25 palavras
  drafts   Claude e Codex escrevem um texto a partir de cada spark (sem ferramentas)
  rewrite  cada texto de IA (40 do benchmark + 60 rascunhos) passa por Claude e Codex,
           no regime naive (prompt "deixa mais humano") e no regime unslop (skill v3)

Saída em BENCH_DIR/skill_run/. Uso: python bench/run_skill_bench.py select sparks drafts rewrite
"""

import json
import os
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agents  # noqa: E402

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
RUN = BENCH / "skill_run"
RUN.mkdir(parents=True, exist_ok=True)
GENRE = {
    "Webtext": "post de blog", "SEO": "artigo para site", "News": "notícia", "Novel": "trecho de conto",
    "Academic": "texto acadêmico", "Wiki": "verbete de enciclopédia",
}
CONC = {"claude": int(os.environ.get("CLAUDE_CONC", 4)), "codex": int(os.environ.get("CODEX_CONC", 4))}
lock = threading.Lock()


def jl_read(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")] if Path(p).exists() else []


def jl_append(p, rec):
    with lock, open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def select():
    rows = jl_read(BENCH / "data" / "detectrlx_general_test.jsonl")
    pairs = {}
    for r in rows:
        pairs.setdefault(r["pair_id"], {})[r["label"]] = r
    pairs = [p for p in pairs.values() if 0 in p and 1 in p]
    rnd = random.Random(2026)
    rnd.shuffle(pairs)
    spark_src, direct = [], []
    per_dom_s, per_dom_d = {}, {}
    for p in pairs:
        h, a = p[0], p[1]
        n = len(h["text"].split())
        if not 150 <= n <= 450:
            continue
        d = h["domain"]
        if per_dom_s.get(d, 0) < 5:
            per_dom_s[d] = per_dom_s.get(d, 0) + 1
            spark_src.append({"pair_id": h["pair_id"], "domain": d, "human": h["text"], "words": n})
        elif per_dom_d.get(d, 0) < 7 and len(direct) < 40:
            per_dom_d[d] = per_dom_d.get(d, 0) + 1
            direct.append({"input_id": "drx-" + a["pair_id"], "pair_id": a["pair_id"], "domain": d,
                           "origin": "detectrl-x", "origin_model": a["model"], "text": a["text"], "human": h["text"]})
    json.dump({"spark_src": spark_src, "direct": direct}, open(RUN / "selection.json", "w"), ensure_ascii=False, indent=1)
    print("seleção:", len(spark_src), "sparks,", len(direct), "textos diretos")


def sparks():
    sel = json.load(open(RUN / "selection.json"))
    out = RUN / "sparks.json"
    if out.exists():
        print("sparks já existem")
        return
    blocks = "\n\n".join(f"### {i}\n{s['human']}" for i, s in enumerate(sel["spark_src"]))
    prompt = (
        "Para cada texto abaixo, escreva um spark: a ideia central em 10 a 25 palavras, em português "
        "brasileiro, tom neutro e telegráfico, com os fatos principais (nomes, números) e sem copiar frases "
        "do texto. Devolva só um JSON válido no formato [{\"id\": 0, \"spark\": \"...\"}, ...].\n\n" + blocks
    )
    meta = agents.complete("claude", prompt, RUN / "ws_sparks")
    txt = meta.get("result", "")
    m = re.search(r"\[.*\]", txt, re.S)
    data = json.loads(m.group(0))
    res = []
    for d in data:
        s = sel["spark_src"][int(d["id"])]
        res.append({**s, "spark": d["spark"].strip()})
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    print("sparks:", len(res), [len(r["spark"].split()) for r in res])


def drafts():
    sp = json.load(open(RUN / "sparks.json"))
    out = RUN / "drafts.jsonl"
    done = {r["input_id"] for r in jl_read(out)}
    jobs = []
    for i, s in enumerate(sp):
        n = int(round(s["words"] / 50.0) * 50)
        for agent in ("claude", "codex"):
            iid = f"{agent}-spark{i}"
            if iid in done:
                continue
            prompt = (f"Escreva um texto em português brasileiro com cerca de {n} palavras, no formato "
                      f"{GENRE[s['domain']]}, a partir desta ideia: {s['spark']}\nResponda só com o texto, sem título.")
            jobs.append((agent, iid, prompt, s))
    print("rascunhos a gerar:", len(jobs))

    def work(job):
        agent, iid, prompt, s = job
        meta = agents.complete(agent, prompt, RUN / "ws_drafts" / iid)
        text = meta.get("result", "").strip()
        jl_append(out, {"input_id": iid, "pair_id": s["pair_id"], "domain": s["domain"], "origin": "spark",
                        "origin_model": agent, "spark": s["spark"], "text": text, "human": s["human"],
                        "seconds": meta.get("seconds"), "exit": meta.get("exit")})
        return iid, len(text.split())

    _pool(jobs, work)


def _pool(jobs, fn):
    sems = {a: threading.Semaphore(c) for a, c in CONC.items()}

    def wrapped(job):
        with sems[job[0]]:
            try:
                return fn(job)
            except Exception as exc:  # noqa: BLE001
                return job[1], f"ERRO {exc}"

    with ThreadPoolExecutor(sum(CONC.values())) as ex:
        futs = [ex.submit(wrapped, j) for j in jobs]
        for k, f in enumerate(as_completed(futs), 1):
            print(f"[{k}/{len(jobs)}]", *f.result(), flush=True)


def rewrite():
    sel = json.load(open(RUN / "selection.json"))
    inputs = sel["direct"] + [d for d in jl_read(RUN / "drafts.jsonl") if d["text"]]
    out = RUN / "rewrites.jsonl"
    done = {(r["input_id"], r["agent"], r["regime"]) for r in jl_read(out) if r.get("output")}
    jobs = [(agent, f"{inp['input_id']}|{agent}|{regime}", regime, inp)
            for inp in inputs for agent in ("claude", "codex") for regime in ("naive", "unslop")
            if (inp["input_id"], agent, regime) not in done]
    print("reescritas a fazer:", len(jobs), "de", len(inputs) * 4)

    def work(job):
        agent, jid, regime, inp = job
        ws = RUN / "ws_rewrite" / jid.replace("|", "__")
        meta = agents.rewrite(agent, regime, inp["text"], ws)
        rec = {"input_id": inp["input_id"], "agent": agent, "regime": regime, "output": meta.get("output", ""),
               "seconds": meta.get("seconds"), "exit": meta.get("exit"), "turns": meta.get("num_turns"),
               "model": meta.get("model"), "ran_gate": _ran_gate(meta), "tracked": True,
               "commands": [c[:400] for c in meta.get("commands", [])],
               "denials": len(meta.get("permission_denials", []) or [])}
        jl_append(out, rec)
        return jid, f"{meta.get('seconds')}s", len(rec["output"].split()), "gate" if rec["ran_gate"] else ""

    _pool(jobs, work)


def _ran_gate(meta):
    return any("unslop_gate" in c for c in meta.get("commands", []))


if __name__ == "__main__":
    for stage in sys.argv[1:]:
        {"select": select, "sparks": sparks, "drafts": drafts, "rewrite": rewrite}[stage]()
