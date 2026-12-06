"""Monta o corpus de treino do detector PT-BR (gate linear e modelo neural).

Fontes, só splits de treino e nada do conjunto de avaliação:
  - DetectRL-X PT, split train: humanos únicos (o texto humano é o mesmo em todas as variantes)
    e o lado de IA de general, polishing e cinco variantes de reescrita (paráfrase, retrotradução,
    condensação, expansão, versão curta);
  - DetectRL-X EN, split train: uma fatia menor (general, polishing, paráfrase) para os detectores
    de base, treinados em inglês, não esquecerem o inglês;
  - dataseek/ptbr-blogs (ODC-BY, C4 de 2019): posts de blog humanos. O blogset-br ficou de fora
    porque vem sem acento, o que ensinaria ao modelo que acento indica IA;
  - textos de Claude e Codex gerados por gen_detector_drafts.py (quando existirem).

IberAuTexTification, Samambas e COLING 2025 ficam fora do treino: são os testes externos do
protocolo (bench/PROTOCOL.md, bench/prep_external.py).

Cada texto vira um recorte que começa em fronteira de frase, com 40 a 400 palavras, para o modelo
não aprender o começo do texto (no DetectRL-X o lado de IA abre com um título colado ao corpo).
Saída: BENCH_DIR/detector/{train,val}.jsonl, separados por grupo (par do DetectRL-X ou documento).
"""

import hashlib
import json
import os
import random
import re
from pathlib import Path

import ijson

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
RAW = BENCH / "raw"
OUT = BENCH / "detector"
OUT.mkdir(parents=True, exist_ok=True)
rnd = random.Random(2026)
AI_VARIANTS = {"general": 9600, "polishing": 2000, "decoder_paraphrasing": 2000, "backtranslation": 2000,
               "condensing": 2000, "expanding": 2000, "general_128": 2000}
EN_VARIANTS = {"general": 3000, "polishing": 1000, "decoder_paraphrasing": 1000}
EN_HUMANS = 5000
SENT_END = re.compile(r"(?<=[.!?…])\s+(?=[\"“(]?[A-ZÁÉÍÓÚÂÊÔÃÕÀÇ0-9—–-])")


def crop(text, lo=40, hi=400):
    """Recorte aleatório que começa e termina em fronteira de frase."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    sents = SENT_END.split(text)
    if len(sents) < 2:
        return text if len(text.split()) >= lo else None
    target = rnd.randint(lo, hi)
    start = rnd.randrange(0, max(1, len(sents) - 1))
    out, n = [], 0
    for s in sents[start:]:
        out.append(s)
        n += len(s.split())
        if n >= target:
            break
    if n < lo:  # começou tarde demais: volta para o início
        out, n = [], 0
        for s in sents:
            out.append(s)
            n += len(s.split())
            if n >= target:
                break
    return " ".join(out) if n >= min(lo, 25) else None


def detectrl(lang="portuguese", variants=AI_VARIANTS, human_cap=None):
    rows, humans = [], {}
    tag = "" if lang == "portuguese" else "-en"
    for v, cap in variants.items():
        k = 0
        with open(RAW / "detectrl-x" / "Binary" / f"binary_{v}_open.json", "rb") as fh:
            for rec in ijson.items(fh, "item"):
                if rec.get("lang") != lang or rec.get("split") != "train":
                    continue
                hid = hashlib.md5(rec["human_written_text"].encode()).hexdigest()
                if human_cap is None or len(humans) < human_cap:
                    humans.setdefault(hid, (rec["human_written_text"], rec["domain"]))
                if k < cap:
                    rows.append({"group": f"drx-{hid}", "text": rec["llm_generated_text"], "label": 1,
                                 "source": f"detectrl-x{tag}/{v}", "model": rec["model"], "domain": rec["domain"]})
                    k += 1
    for hid, (t, dom) in humans.items():
        rows.append({"group": f"drx-{hid}", "text": t, "label": 0, "source": f"detectrl-x{tag}/human",
                     "model": "human", "domain": dom})
    lang_code = "pt" if lang == "portuguese" else "en"
    return [{**r, "lang": lang_code} for r in rows]


def blogs(n=6000):
    """Posts de blog humanos do C4 (2019, antes do ChatGPT), via dataseek/ptbr-blogs, em NFC.

    Usa os primeiros n posts da amostra; gen_detector_drafts.py tira os sparks do fim dela.
    """
    p = RAW / "ptbr-blogs" / "sample.jsonl"
    if not p.exists():
        return []
    rows = []
    for k, line in enumerate(open(p, encoding="utf-8")):
        if k >= n:
            break
        d = json.loads(line)
        rows.append({"group": f"blog-{d['id']}", "text": d["text"], "label": 0, "source": "ptbr-blogs",
                     "model": "human", "domain": "blog", "lang": "pt"})
    return rows


def agent_drafts():
    p = OUT / "agent_drafts.jsonl"
    if not p.exists():
        return []
    rows = []
    for line in open(p, encoding="utf-8"):
        d = json.loads(line)
        if d.get("text"):
            rows.append({"group": f"agent-{d['group']}", "text": d["text"], "label": 1, "source": f"agent/{d['kind']}",
                         "model": d["agent"], "domain": "blog", "lang": "pt"})
    return rows


def main():
    # a ordem importa: os recortes de DetectRL-X PT e blogs saem iguais aos da primeira versão
    # (mesma semente), e o cache das notas dos professores continua valendo
    rows = detectrl() + blogs() + detectrl("english", EN_VARIANTS, EN_HUMANS) + agent_drafts()
    out = []
    for r in rows:
        c = crop(r["text"])
        if c:
            out.append({**r, "text": c, "words": len(c.split())})
    groups = sorted({r["group"] for r in out})
    rnd.shuffle(groups)
    val = set(groups[: len(groups) // 20])
    tr = [r for r in out if r["group"] not in val]
    va = [r for r in out if r["group"] in val]
    rnd.shuffle(tr)
    for name, data in (("train", tr), ("val", va)):
        with open(OUT / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for i, r in enumerate(data):
                fh.write(json.dumps({"id": f"{name}-{i}", **r}, ensure_ascii=False) + "\n")
    from collections import Counter
    print("train", len(tr), Counter((r["source"], r["label"]) for r in tr).most_common())
    print("train por língua", Counter(r["lang"] for r in tr))
    print("val", len(va), Counter(r["label"] for r in va))


if __name__ == "__main__":
    main()
