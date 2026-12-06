"""Copia para o Space o que ele serve: o gate em JS, as regras, a camada linear, duas amostras e os
resultados do benchmark externo. Rode antes de publicar: python3 space/sync.py
"""

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "space"


def main():
    (SPACE / "gate").mkdir(exist_ok=True)
    (SPACE / "data").mkdir(exist_ok=True)
    for name in ("unslop_gate.mjs", "rules.json", "ai_model.json"):
        src = ROOT / "scripts" / name
        if src.exists():
            shutil.copy(src, SPACE / "gate" / name)
            print("gate/" + name)
    samples = {
        "ai": (ROOT / "tests" / "fixtures" / "slop_ptbr.md").read_text(encoding="utf-8"),
        "human": (ROOT / "tests" / "fixtures" / "human_ptbr.md").read_text(encoding="utf-8"),
    }
    (SPACE / "data" / "samples.json").write_text(json.dumps(samples, ensure_ascii=False), encoding="utf-8")
    print("data/samples.json")
    ext = ROOT / "bench" / "results" / "external.json"
    if ext.exists():
        r = json.loads(ext.read_text(encoding="utf-8"))
        keep = {"date": r["date"], "protocol_sha256": r["protocol_sha256"], "external": {}, "in_distribution": {}}
        for group in ("external", "in_distribution"):
            for s, models in r[group].items():
                keep[group][s] = {m: {k: v for k, v in x.items() if k in ("auc", "humans_flagged_at_val_thr", "detected_at_val_thr", "n")}
                                  for m, x in models.items()}
        (SPACE / "data" / "results.json").write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
        print("data/results.json")


if __name__ == "__main__":
    main()
