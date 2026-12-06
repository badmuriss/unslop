"""Testes do unslop_gate: comportamento esperado e paridade Python x JS.

Rode com:  python3 -m unittest discover -s tests
A paridade usa o Node (>= 20). Sem Node no PATH, esses testes são pulados.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import unslop_gate  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
GATE = unslop_gate.Gate()
NODE = shutil.which("node")

UNIFORM = (
    'A equipe revisou o contrato com o fornecedor ontem cedo. O prazo de entrega fico'
    'u para a segunda semana de março. O valor final subiu pouco em relação à propost'
    'a inicial. A diretoria aprovou a compra sem pedir nenhuma mudança extra. O setor'
    ' financeiro vai pagar em três parcelas iguais e fixas. A primeira parcela vence '
    'logo depois da entrega do material. O fornecedor prometeu mandar a nota fiscal n'
    'o mesmo dia útil. A equipe de compras guarda uma cópia de tudo no sistema intern'
    'o.'
)

INLINE = [
    "Texto curto.",
    "",
    "Ele chegou às 3h. Ninguém viu. Foi embora. Voltou?\nSim.",
    "Uma frase com emoji 🧪 no meio — e um travessão depois do astral 𝔸.",
    "Linha com aspas \"retas\" e “curvas”.",
    "O cliente usa a API da Meta e o CRM próprio, mais a planilha do financeiro.",
    "A com\u00adputação ficou pronta. Simples. Direto. Sem volta. Depois disso, a equipe seguiu.",
    UNIFORM,
    "— Volte quatro segundos — disse ela.\nTomás voltou. Ninguém falou — e o silêncio pesou.",
    "Ela olhou o relógio. — Já é tarde — respondeu Ana, sem pressa.",
]


# modelo sintético pequeno: testa a camada linear sem depender dos pesos treinados
AI_TEST_MODEL = {
    "version": "test", "lang": "pt", "min_words": 5, "bias": -1.2,
    "bands": {"media": 0.4, "alta": 0.7},
    "labels": {"s:sent_mean": "frases longas em média", "p:comma": "vírgulas"},
    "features": [
        ["p:comma", 0.08, 15.0], ["p:dash", 0.4, 5.0], ["p:number", 0.02, 10.0],
        ["r:crutch", 0.3, 5.0], ["r:gerund_tail", 0.25, 4.0], ["s:long_words", 0.03, 20.0],
        ["s:sent_cv", -0.9, 2.0], ["s:sent_mean", 0.04, 40.0], ["s:ttr", -0.6, 1.0], ["s:word_len", 0.12, 8.0],
        ["w:a", 0.05, 6.0], ["w:além disso", 1.5, 3.0], ["w:de", 0.06, 8.0], ["w:é", -0.1, 5.0], ["w:não é", 0.7, 2.0],
    ],
}


def run_js(path=None, text=None, source=None, ai_model=None):
    cmd = [NODE, str(ROOT / "scripts" / "unslop_gate.mjs"), "--json"]
    if source:
        cmd += ["--source", str(source)]
    if ai_model:
        cmd += ["--ai-model", str(ai_model)]
    cmd.append(str(path) if path else "-")
    out = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf-8")
    if out.returncode not in (0, 1):
        raise RuntimeError(out.stderr)
    return json.loads(out.stdout)


def comparable(res):
    keep = ("rule", "check", "severity", "start", "end", "line", "excerpt")
    return {
        "lang": res["lang"],
        "pass": res["pass"],
        "checks": res["checks"],
        "findings": [{k: f[k] for k in keep} for f in res["findings"]],
        "score": res["score"]["weighted"],
        "stats": {k: v for k, v in res["stats"].items()},
    }


class Behaviour(unittest.TestCase):
    def check(self, name):
        return GATE.analyze((FIX / name).read_text(encoding="utf-8"))

    def test_slop_ptbr_fails_core_checks(self):
        res = self.check("slop_ptbr.md")
        for cid in ("U3", "U4", "U5", "U6", "U7", "P1", "P2", "P3", "P4", "P5", "P7", "P8"):
            self.assertEqual(res["checks"][cid]["status"], "fail", cid)
        self.assertFalse(res["pass"])

    def test_human_ptbr_passes(self):
        res = self.check("human_ptbr.md")
        self.assertTrue(res["pass"], res["failed_checks"])
        self.assertEqual(res["findings"], [])

    def test_markup_is_masked(self):
        res = self.check("markup_ptbr.md")
        rules = {f["rule"] for f in res["findings"]}
        self.assertNotIn("neg_parallel", rules)  # só aparece em código e inline code
        self.assertNotIn("callcenter_gerund", rules)
        self.assertNotIn("vague_attribution", rules)  # só aparece em citação
        dashes = [f for f in res["findings"] if f["rule"] == "travessao"]
        self.assertEqual(len(dashes), 1)  # fala de ficção e intervalo numérico ficam de fora
        self.assertEqual(res["checks"]["U4"]["status"], "fail")  # duas listas de 3

    def test_abbreviations_do_not_split(self):
        text = "A Dra. Ana e o Sr. J. R. Lima chegaram cedo. Depois foram embora."
        res = GATE.analyze(text)
        self.assertEqual(res["stats"]["sentences"], 2)

    def test_english(self):
        res = self.check("slop_en.md")
        self.assertEqual(res["lang"], "en")
        self.assertEqual(res["checks"]["P1"]["status"], "n/a")
        self.assertEqual(res["checks"]["U1"]["status"], "fail")

    def test_unicode_scan_and_clean(self):
        raw = (FIX / "unicode_ptbr.md").read_text(encoding="utf-8")
        res = GATE.analyze(raw)
        self.assertEqual(res["checks"]["P6"]["status"], "fail")
        cleaned = GATE.clean(raw)
        self.assertNotIn("​", cleaned)
        self.assertNotIn("﻿", cleaned)
        self.assertIn("palavra", cleaned)
        self.assertIn("👨‍👩‍👧", cleaned)  # ZWJ de emoji fica
        self.assertEqual(GATE.analyze(cleaned)["checks"]["P6"]["status"], "pass")

    def test_soft_hyphen_is_low_and_removed(self):
        text = "A com\u00adputação ficou pronta ontem à tarde."
        res = GATE.analyze(text)
        self.assertEqual(res["checks"]["P6"]["status"], "pass")
        self.assertTrue(any(f["rule"] == "invisible_unicode" and f["severity"] == "baixa" for f in res["findings"]))
        self.assertIn("computação", GATE.clean(text))

    def test_source_ignores_clause_starts(self):
        src = "A loja abriu em março e vendeu bem."
        out = "— Pra quem? A loja abriu em março; Ficou cheia. 👉 Manda mensagem. \"Esse mês foi bom\", disse Carla [VERIFICAR]."
        names = [f["excerpt"] for f in GATE.analyze(out, source=src)["findings"] if f["rule"] == "new_name"]
        self.assertEqual(names, ["Carla"])

    def test_dialogue_dashes(self):
        fic = "— Volte quatro segundos — disse ela. — Foi aqui.\nTomás voltou. Ninguém falou — e o silêncio pesou."
        res = GATE.analyze(fic)
        p1 = [f for f in res["findings"] if f["rule"] == "travessao"]
        self.assertEqual(len(p1), 1)  # só o travessão da narração
        flat = GATE.analyze("Ela olhou o relógio. — Já é tarde — respondeu Ana, sem pressa.")
        self.assertEqual(len([f for f in flat["findings"] if f["rule"] == "travessao"]), 1)

    def test_rhythm(self):
        res = GATE.analyze(UNIFORM)
        self.assertIn("low_burstiness", {f["rule"] for f in res["findings"]})
        stac = GATE.analyze("Depois disso, a equipe seguiu o plano sem mudar nada. Simples. Direto. Sem volta.")
        self.assertIn("short_run", {f["rule"] for f in stac["findings"]})
        human = (FIX / "human_ptbr.md").read_text(encoding="utf-8")
        self.assertEqual(GATE.analyze(human)["checks"]["U6"]["status"], "pass")

    def test_ai_layer(self):
        g = unslop_gate.Gate(ai_model=AI_TEST_MODEL)
        ai = g.analyze("Além disso, a equipe, de fato, não é lenta: ela avança, além disso, com calma.", lang="pt")["ai"]
        self.assertEqual(ai["band"], "alta")
        self.assertEqual(ai["top"][0]["feature"], "\"além disso\"")
        self.assertEqual(g.analyze("Curto demais.", lang="pt")["ai"]["band"], "curto")
        self.assertIsNone(g.analyze("This is English text with enough words to score here.", lang="en")["ai"])
        off = unslop_gate.Gate(ai_model={})
        self.assertIsNone(off.analyze(UNIFORM, lang="pt")["ai"])

    @unittest.skipUnless((ROOT / "scripts" / "ai_model.json").exists(), "sem ai_model.json")
    def test_ai_model_ranks_fixtures(self):
        slop = GATE.analyze((FIX / "slop_ptbr.md").read_text(encoding="utf-8"))["ai"]
        human = GATE.analyze((FIX / "human_ptbr.md").read_text(encoding="utf-8"))["ai"]
        self.assertGreater(slop["score"], human["score"])

    def test_source_diff(self):
        src = "Reunião com a Ana na terça. Fechamos 12 pedidos."
        out = "Na terça, a Ana fechou 12 pedidos com a Trilha e 30 devoluções."
        res = GATE.analyze(out, source=src)
        rules = [(f["rule"], f["excerpt"]) for f in res["findings"]]
        self.assertIn(("new_name", "Trilha"), rules)
        self.assertIn(("new_number", "30"), rules)
        self.assertNotIn(("new_number", "12"), rules)
        self.assertEqual(res["checks"]["U2"]["status"], "fail")

    def test_readme_dogfooding(self):
        res = GATE.analyze((ROOT / "README.md").read_text(encoding="utf-8"), lang="en")
        self.assertEqual(res["findings"], [], [(f["line"], f["rule"], f["excerpt"]) for f in res["findings"]])

    def test_cli_exit_codes(self):
        script = str(ROOT / "scripts" / "unslop_gate.py")
        ok = subprocess.run([sys.executable, script, str(FIX / "human_ptbr.md")], capture_output=True)
        bad = subprocess.run([sys.executable, script, str(FIX / "slop_ptbr.md")], capture_output=True)
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(bad.returncode, 1)


@unittest.skipUnless(NODE, "node não encontrado")
class Parity(unittest.TestCase):
    def assertParity(self, py, js, label):
        a, b = comparable(py), comparable(js)
        for k in ("stats",):
            for sk, v in a[k].items():
                self.assertAlmostEqual(v, b[k][sk], places=2, msg=f"{label}: stats.{sk}")
            a.pop(k)
            b.pop(k)
        self.assertEqual(a, b, label)

    def test_fixtures(self):
        for path in sorted(FIX.glob("*.md")):
            py = GATE.analyze(path.read_text(encoding="utf-8"))
            js = run_js(path=path)
            self.assertParity(py, js, path.name)

    def test_inline(self):
        for text in INLINE:
            self.assertParity(GATE.analyze(text), run_js(text=text), repr(text[:30]))

    def test_ai_layer(self):
        g = unslop_gate.Gate(ai_model=AI_TEST_MODEL)
        texts = [p.read_text(encoding="utf-8") for p in sorted(FIX.glob("*.md"))] + INLINE
        texts.append("Além disso, a equipe não é lenta.\n\nOutro parágrafo, com 12,5% e 𝔸 e emoji 🧪, além disso, de novo.")
        with tempfile.TemporaryDirectory() as tmp:
            mp = Path(tmp) / "m.json"
            mp.write_text(json.dumps(AI_TEST_MODEL), encoding="utf-8")
            for text in texts:
                a = g.analyze(text)["ai"]
                b = run_js(text=text, ai_model=mp)["ai"]
                label = repr(text[:30])
                if a is None or b is None:
                    self.assertEqual(a, b, label)
                    continue
                self.assertEqual((a["band"], a["words"]), (b["band"], b["words"]), label)
                if a["score"] is not None:
                    self.assertAlmostEqual(a["score"], b["score"], delta=1e-4, msg=label)
                self.assertEqual([t["feature"] for t in a["top"]], [t["feature"] for t in b["top"]], label)
                self.assertEqual([(p["start"], p["end"], p["line"], p["words"]) for p in a["paragraphs"]],
                                 [(p["start"], p["end"], p["line"], p["words"]) for p in b["paragraphs"]], label)
                for pa, pb in zip(a["paragraphs"], b["paragraphs"]):
                    self.assertAlmostEqual(pa["score"], pb["score"], delta=1e-4, msg=label)

    def test_source(self):
        src = FIX / "human_ptbr.md"
        out = FIX / "slop_ptbr.md"
        py = GATE.analyze(out.read_text(encoding="utf-8"), source=src.read_text(encoding="utf-8"))
        self.assertParity(py, run_js(path=out, source=src), "source")
        with tempfile.TemporaryDirectory() as tmp:
            s_path = Path(tmp) / "src.md"
            s_path.write_text("A loja abriu em março e vendeu bem.", encoding="utf-8")
            text = "— Pra quem? A loja abriu em março; Ficou cheia. \"Esse mês foi bom\", disse Carla [VERIFICAR] em 2025."
            py = GATE.analyze(text, source=s_path.read_text(encoding="utf-8"))
            self.assertParity(py, run_js(text=text, source=s_path), "source inline")


if __name__ == "__main__":
    unittest.main()
