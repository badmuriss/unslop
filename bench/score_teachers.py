"""Notas dos detectores professores para o corpus do detector, com cache por hash do texto.

Professores: desklib v1.01, Fakespot RoBERTa e tropa-mini, os três detectores entre os mais
baixados do Hub que separam humano de IA em português sem marcar humano em massa (benchmark 1).
Saída: BENCH_DIR/detector/teacher__<nome>.json, {md5(texto): P(IA)}.
"""

import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detectors  # noqa: E402

BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
DET = BENCH / "detector"
TEACHERS = ["fakespot-roberta", "desklib-v1.01", "tropa-mini"]


def h(t):
    return hashlib.md5(t.encode("utf-8")).hexdigest()


def load_texts(extra=()):
    texts = {}
    for name in ("train", "val", *extra):
        p = DET / f"{name}.jsonl"
        if p.exists():
            for line in open(p, encoding="utf-8"):
                t = json.loads(line)["text"]
                texts[h(t)] = t
    return texts


def main(extra=()):
    texts = load_texts(extra)
    for t in TEACHERS:
        cache_p = DET / f"teacher__{t}.json"
        cache = json.loads(cache_p.read_text()) if cache_p.exists() else {}
        todo = [k for k in texts if k not in cache]
        print(t, "a pontuar:", len(todo), "de", len(texts), flush=True)
        for s in range(0, len(todo), 4000):  # grava em blocos para poder retomar
            chunk = todo[s : s + 4000]
            for k, p in zip(chunk, detectors.score(t, [texts[k] for k in chunk])):
                cache[k] = p
            cache_p.write_text(json.dumps(cache))
            print(f"  {t}: {min(s + 4000, len(todo))}/{len(todo)}", flush=True)


if __name__ == "__main__":
    main(tuple(sys.argv[1:]))
