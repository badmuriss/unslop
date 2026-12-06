"""Gera texto de IA atual em PT-BR para treinar o detector: Claude e Codex escrevendo posts de blog.

1. sparks: Claude resume trechos de posts humanos do ptbr-blogs em ideias de 10 a 25 palavras.
2. drafts: Claude e Codex escrevem um post por spark, sem ferramentas e sem guia de estilo.
3. naive: parte dos rascunhos passa pelo prompt "deixa mais humano", o caso difícil para detector.

Nenhum desses textos entra no benchmark do skill. Saída: BENCH_DIR/detector/agent_drafts.jsonl.
Uso: python bench/gen_detector_drafts.py sparks drafts naive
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
OUT = BENCH / "detector"
OUT.mkdir(parents=True, exist_ok=True)
N_SPARKS = int(os.environ.get("N_SPARKS", 250))
N_NAIVE = int(os.environ.get("N_NAIVE", 100))
CONC = {"claude": 4, "codex": 4}
lock = threading.Lock()


def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")] if Path(p).exists() else []


def append(rec):
    with lock, open(OUT / "agent_drafts.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def sparks():
    out = OUT / "blog_sparks.json"
    have = json.load(open(out)) if out.exists() else []
    if len(have) >= N_SPARKS:
        print("sparks prontos:", len(have))
        return
    lines = open(BENCH / "raw" / "ptbr-blogs" / "sample.jsonl", encoding="utf-8").read().splitlines()
    posts = []
    for line in lines[11000:]:  # o treino usa os primeiros 6000; os sparks vêm do fim da amostra
        t = json.loads(line)["text"]
        paras = [p.strip() for p in t.split("\n") if len(p.split()) >= 20]
        if len(paras) < 4:  # post sem quebra de linha: corta por frase
            paras = [p for p in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÀÇ])", t) if p.strip()]
        start = len(paras) // 3
        ex, n = [], 0
        for p in paras[start:]:
            ex.append(p)
            n += len(p.split())
            if n >= 400:
                break
        if 150 <= n <= 900 and not re.search(r"https?://|<[a-z]+", " ".join(ex)):
            posts.append(" ".join(ex))
    used = {s["post"][:200] for s in have}
    batch = [p for p in posts if p[:200] not in used][: N_SPARKS - len(have)]
    for k in range(0, len(batch), 25):
        chunk = batch[k : k + 25]
        blocks = "\n\n".join(f"### {i}\n{p[:2500]}" for i, p in enumerate(chunk))
        prompt = ("Para cada post abaixo, escreva a ideia central em 10 a 25 palavras, em português, tom neutro "
                  "e telegráfico, sem copiar frases. Diga também o tipo de post (pessoal, opinião, tutorial, "
                  "resenha, notícia, receita, viagem ou outro). Devolva só JSON válido: "
                  "[{\"id\": 0, \"tipo\": \"...\", \"spark\": \"...\"}, ...]\n\n" + blocks)
        meta = agents.complete("claude", prompt, OUT / "ws" / f"sparks{k}")
        m = re.search(r"\[.*\]", meta.get("result", ""), re.S)
        if not m:
            print("lote sem JSON", k)
            continue
        for d in json.loads(m.group(0)):
            i = int(d["id"])
            if 0 <= i < len(chunk):
                have.append({"post": chunk[i], "words": len(chunk[i].split()), "tipo": d.get("tipo", "outro"),
                             "spark": d["spark"].strip()})
        json.dump(have, open(out, "w"), ensure_ascii=False, indent=1)
        print("sparks:", len(have), flush=True)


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
            if k % 20 == 0 or k == len(jobs):
                print(f"[{k}/{len(jobs)}]", *f.result(), flush=True)


def drafts():
    sp = json.load(open(OUT / "blog_sparks.json"))
    done = {(r["group"], r["agent"], r["kind"]) for r in jl(OUT / "agent_drafts.jsonl")}
    jobs = []
    for i, s in enumerate(sp):
        agent = "claude" if i % 2 == 0 else "codex"  # um agente por spark: mais temas, mesmo custo
        if (f"s{i}", agent, "draft") in done:
            continue
        n = max(150, min(700, int(round(s["words"] / 50.0) * 50)))
        prompt = (f"Escreva um post de blog em português brasileiro, tipo {s['tipo']}, com cerca de {n} palavras, "
                  f"a partir desta ideia: {s['spark']}\nResponda só com o texto do post, sem título.")
        jobs.append((agent, f"s{i}", prompt))

    def work(job):
        agent, gid, prompt = job
        meta = agents.complete(agent, prompt, OUT / "ws" / f"{gid}-{agent}")
        text = meta.get("result", "").strip()
        append({"group": gid, "agent": agent, "kind": "draft", "text": text})
        return gid, len(text.split())

    print("rascunhos a gerar:", len(jobs))
    _pool(jobs, work)


def naive():
    rows = jl(OUT / "agent_drafts.jsonl")
    done = {(r["group"], r["agent"]) for r in rows if r["kind"] == "naive"}
    drafts_ = [r for r in rows if r["kind"] == "draft" and r["text"]]
    random.Random(5).shuffle(drafts_)
    jobs = []
    for d in drafts_[:N_NAIVE]:
        agent = "codex" if d["agent"] == "claude" else "claude"  # reescreve com o outro agente
        if (d["group"], agent) not in done:
            jobs.append((agent, d["group"], d["text"]))

    def work(job):
        agent, gid, text = job
        meta = agents.rewrite(agent, "naive", text, OUT / "ws" / f"{gid}-naive-{agent}")
        append({"group": gid, "agent": agent, "kind": "naive", "text": meta.get("output", "")})
        return gid, len(meta.get("output", "").split())

    print("reescritas a gerar:", len(jobs))
    _pool(jobs, work)


if __name__ == "__main__":
    for stage in sys.argv[1:]:
        {"sparks": sparks, "drafts": drafts, "naive": naive}[stage]()
