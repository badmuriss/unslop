#!/usr/bin/env python3
"""unslop_gate: verificador determinístico de marcas de texto gerado por IA.

Implementa a parte mecânica do eval.md do skill unslop (U1 a U8, P1 a P8) e
uma camada de estilometria. Só usa a biblioteca padrão. As regras moram em
rules.json, o mesmo arquivo lido por unslop_gate.mjs (versão para navegador e
Node), e as duas versões precisam dar o mesmo resultado para o mesmo texto.

Uso:
    python3 unslop_gate.py texto.md
    python3 unslop_gate.py texto.md --json
    python3 unslop_gate.py saida.md --source original.md   # liga a checagem U2
    python3 unslop_gate.py texto.md --clean > limpo.md      # remove Unicode invisível

Código de saída: 0 passa, 1 falha, 2 erro de uso.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

RULES_PATH = Path(__file__).with_name("rules.json")

CHECKS_U = ["U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8"]
CHECKS_P = ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]

WS = " \t\n\r\f\v                 　"
OPENERS = "\"'“‘«(—–-[¿¡*_"
CLOSERS = "\"'”’»)]*_"

PT_HINTS = set(
    "de que não uma um para com os do da em é se na no mais por como mas foi ao das tem seu sua ou ser quando muito nos já está também isso ela entre sem mesmo você são pra".split()
)
EN_HINTS = set(
    "the of and to in is that it for was on with be at by this have from or an are not but what all were when we there can your which their if will would has been more".split()
)
QUESTION_ANSWER = re.compile(r"^(?:sim|não|nao|a resposta|claro|depende|yes|no|the answer)\b", re.I)
PROPER_STOP = set(
    "eu ele ela nós eles elas você vocês o a os as um uma de da do em no na e mas se que para por com i you he she we they the a an in on of and but if".split()
)


def _is_ws(c: str) -> bool:
    return c in WS


def _lstrip_ws(s: str) -> str:
    i = 0
    while i < len(s) and s[i] in WS:
        i += 1
    return s[i:]


def _norm_ws(s: str) -> str:
    return " ".join(t for t in "".join(" " if c in WS else c for c in s).split(" ") if t)


def _is_upper(c: str) -> bool:
    return c.isupper()


def _is_alnum(c: str) -> bool:
    return c.isalnum()


def load_rules(path: str | Path | None = None) -> dict:
    with open(path or RULES_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _compile(pattern: str, flags: str = "i") -> re.Pattern:
    p = pattern.replace("{L}", r"[^\W\d_]").replace("{W}", r"[^\W_]")
    f = re.UNICODE
    if "i" in flags:
        f |= re.IGNORECASE
    return re.compile(p, f)


WORD_RE = _compile(r"{W}+(?:['’-]{W}+)*", "")
NUMBER_RE = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
TRIAD_RE = _compile(r"(?<!{W})({L}+), ({L}+),? (?:e|ou|and|or) ({L}+)(?!{W})", "")
HEADING_RE = re.compile(r"^[ ]{0,3}#{1,6}[ \t]+")
LIST_RE = re.compile(r"^[ \t]*(?:[-*+]|[0-9]+[.)])[ \t]+")
TABLE_RE = re.compile(r"^[ \t]*\|")
QUOTE_RE = re.compile(r"^[ \t]*>")
HR_RE = re.compile(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$")
BOLD_HEADER_RE = re.compile(r"^[ \t]*(?:[-*+]|[0-9]+[.)])[ \t]+\*\*[^*\n]{1,60}?(?::\*\*|\*\*[ \t]*:)")
BOLD_RE = re.compile(r"\*\*[^*\n]+\*\*")
SENT_END_RE = re.compile(r"[.!?…]+[\"'”’»)\]]*")


def _blank(chars: list, start: int, end: int) -> None:
    for i in range(start, end):
        if chars[i] != "\n":
            chars[i] = " "


def mask_markup(text: str) -> str:
    """Troca código, URLs e comentários HTML por espaços, preservando offsets."""
    chars = list(text)
    for rx, fl in ((r"```.*?(?:```|\Z)", re.S), (r"<!--.*?(?:-->|\Z)", re.S)):
        for m in re.finditer(rx, "".join(chars), fl):
            _blank(chars, m.start(), m.end())
    for rx in (r"`[^`\n]+`", r"https?://[^\s)>\]]+"):
        for m in re.finditer(rx, "".join(chars)):
            _blank(chars, m.start(), m.end())
    return "".join(chars)


def _lines(text: str):
    out, pos = [], 0
    for raw in text.split("\n"):
        out.append((pos, pos + len(raw), raw))
        pos += len(raw) + 1
    return out


def _kind(line: str) -> str:
    if _lstrip_ws(line) == "":
        return "blank"
    if HR_RE.match(line):
        return "hr"
    if HEADING_RE.match(line):
        return "heading"
    if QUOTE_RE.match(line):
        return "quote"
    if TABLE_RE.match(line):
        return "table"
    if LIST_RE.match(line):
        return "list"
    return "prose"


def structure(masked: str):
    """Devolve linhas classificadas, parágrafos (prosa e itens de lista) e listas."""
    lines = _lines(masked)
    kinds = [_kind(l[2]) for l in lines]
    paragraphs, lists = [], []
    cur, cur_list, prev = None, None, "blank"
    for (s, e, raw), k in zip(lines, kinds):
        if k == "list":
            m = LIST_RE.match(raw)
            cur = {"kind": "list", "start": s + m.end(), "end": e}
            paragraphs.append(cur)
            if cur_list is None:
                cur_list = {"items": 0, "start": s}
                lists.append(cur_list)
            cur_list["items"] += 1
            prev = "list"
        elif k == "prose":
            if cur is not None and prev == "list" and raw[:1] in (" ", "\t"):
                cur["end"] = e  # continuação indentada do item
            elif cur is not None and prev == "prose":
                cur["end"] = e  # quebra de linha dentro do parágrafo
                continue
            else:
                cur = {"kind": "prose", "start": s, "end": e}
                paragraphs.append(cur)
                cur_list = None
                prev = "prose"
        elif k == "blank":
            cur = None
            prev = "blank"
        else:
            cur, cur_list, prev = None, None, k
    return lines, kinds, paragraphs, lists


def split_sentences(masked: str, start: int, end: int, abbrevs: set) -> list:
    out = []
    i = start
    while i < end and _is_ws(masked[i]):
        i += 1
    s0 = i
    for m in SENT_END_RE.finditer(masked, start, end):
        e = m.end()
        if e < end and not _is_ws(masked[e]):
            continue
        j = e
        while j < end and _is_ws(masked[j]):
            j += 1
        if j < end:
            nc = masked[j]
            if not (_is_upper(nc) or nc in "0123456789" or nc in OPENERS):
                continue
        punct = m.group(0).rstrip(CLOSERS)
        if punct == ".":
            w = m.start()
            while w > start and (_is_alnum(masked[w - 1]) or masked[w - 1] == "."):
                w -= 1
            tok = masked[w : m.start()].lower()
            if tok in abbrevs:
                continue
            if len(tok) == 1 and tok.isalpha() and _is_upper(masked[w]):
                continue
        if m.start() >= s0:
            out.append((s0, e))
        s0 = j
    if s0 < end:
        e = end
        while e > s0 and _is_ws(masked[e - 1]):
            e -= 1
        if e > s0:
            out.append((s0, e))
    return [(a, b) for a, b in out if WORD_RE.search(masked, a, b)]


def word_count(text: str, a: int = 0, b: int | None = None) -> int:
    b = len(text) if b is None else b
    return sum(1 for _ in WORD_RE.finditer(text, a, b))


AI_MODEL_PATH = Path(__file__).with_name("ai_model.json")
QUOTE_CHARS = "\"“”«»"


def ai_features(content: str, a: int, b: int, sent_lens: list, rule_counts: dict, vocab=None) -> tuple:
    """Features da camada linear para content[a:b]. vocab=None devolve todas (modo de treino)."""
    seg = content[a:b]
    toks = [m.group(0).lower() for m in WORD_RE.finditer(seg)]
    n = len(toks)
    if n == 0:
        return {}, 0
    per = 100.0 / n
    f = {}
    counts = {}
    for i, t in enumerate(toks):
        counts[t] = counts.get(t, 0) + 1
        if i + 1 < n:
            bg = t + " " + toks[i + 1]
            counts[bg] = counts.get(bg, 0) + 1
    for k, c in counts.items():
        if vocab is None or ("w:" + k) in vocab:
            f["w:" + k] = c * per
    if sent_lens:
        mean = sum(sent_lens) / len(sent_lens)
        f["s:sent_mean"] = mean
        if len(sent_lens) >= 2 and mean:
            f["s:sent_cv"] = math.sqrt(sum((x - mean) ** 2 for x in sent_lens) / len(sent_lens)) / mean
    f["s:word_len"] = sum(len(t) for t in toks) / n
    f["s:long_words"] = sum(1 for t in toks if len(t) >= 10) * per
    head = toks[:300]
    f["s:ttr"] = len(set(head)) / len(head)
    for name, chars in (("p:comma", ","), ("p:semicolon", ";"), ("p:colon", ":"), ("p:paren", "("),
                        ("p:quote", QUOTE_CHARS), ("p:dash", "—–"), ("p:question", "?"), ("p:exclam", "!")):
        c = sum(1 for ch in seg if ch in chars)
        if c:
            f[name] = c * per
    nd = len(NUMBER_RE.findall(seg))
    if nd:
        f["p:number"] = nd * per
    for rid, c in rule_counts.items():
        f["r:" + rid] = c * per
    return f, n


def ai_score(model: dict, f: dict) -> float:
    z = model["bias"]
    for name, w, clip in model["features"]:
        x = f.get(name, 0.0)
        z += w * (x if x < clip else clip)
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def detect_lang(text: str) -> str:
    toks = [m.group(0).lower() for m in WORD_RE.finditer(text)]
    pt = sum(1 for t in toks if t in PT_HINTS)
    en = sum(1 for t in toks if t in EN_HINTS)
    return "en" if en > pt else "pt"


def _hexrange(r):
    return int(r[0], 16), int(r[1], 16), r[2] if len(r) > 2 else ""


def _in_ranges(cp: int, ranges) -> bool:
    return any(a <= cp <= b for a, b in ranges)


class Gate:
    def __init__(self, rules: dict | None = None, ai_model: dict | None = None):
        self.rules = rules or load_rules()
        if ai_model is None and AI_MODEL_PATH.exists():
            ai_model = json.loads(AI_MODEL_PATH.read_text(encoding="utf-8"))
        self.ai_model = ai_model or None
        self.ai_vocab = {name for name, _, _ in self.ai_model["features"]} if self.ai_model else set()
        self.weights = self.rules["severity_weights"]
        self.abbrevs = set(self.rules["abbreviations"])
        self.dialogue_verbs = set(self.rules.get("dialogue_verbs", []))
        self.compiled = [(r, _compile(r["pattern"], r.get("flags", "i"))) for r in self.rules["rules"]]
        inv = self.rules["invisible"]
        self.inv_crit = [_hexrange(r) for r in inv["critica"]]
        self.inv_drop = [_hexrange(r) for r in inv.get("baixa_remove", [])]
        self.inv_low = [_hexrange(r) for r in inv["baixa"]] + self.inv_drop
        self.zwj = int(inv["zwj"], 16)
        self.emoji = [(int(a, 16), int(b, 16)) for a, b in self.rules["emoji_ranges"]]
        self.homo = {int(k, 16): v for k, v in self.rules["homoglyphs"].items()}

    # ------------------------------------------------------------------ util
    def _is_emoji(self, ch: str) -> bool:
        return bool(ch) and _in_ranges(ord(ch), self.emoji)

    def _finding(self, text, rule_id, check, sev, start, end, message, fix="", excerpt=None):
        ex = excerpt if excerpt is not None else text[start:end]
        ex = _norm_ws(ex)
        if len(ex) > 80:
            ex = ex[:79] + "…"
        return {
            "rule": rule_id,
            "check": check,
            "severity": sev,
            "start": start,
            "end": end,
            "line": text.count("\n", 0, start) + 1,
            "excerpt": ex,
            "message": message,
            "fix": fix,
        }

    # -------------------------------------------------------------- unicode
    def scan_unicode(self, text: str):
        found = []
        i, n = 0, len(text)
        while i < n:
            cp = ord(text[i])
            label, sev = None, None
            for a, b, name in self.inv_crit:
                if a <= cp <= b:
                    label, sev = name, "critica"
                    break
            if label is None:
                for a, b, name in self.inv_low:
                    if a <= cp <= b:
                        label, sev = name, "baixa"
                        break
            if label is None and cp == self.zwj:
                prev = text[i - 1] if i > 0 else ""
                nxt = text[i + 1] if i + 1 < n else ""
                if not (self._is_emoji(prev) or self._is_emoji(nxt)):
                    label, sev = "zero width joiner fora de emoji", "critica"
            if label is None and 0xFE00 <= cp <= 0xFE0F:
                prev = text[i - 1] if i > 0 else ""
                if prev and prev.isalpha():
                    label, sev = "seletor de variação após letra", "critica"
            if label is None:
                i += 1
                continue
            j = i + 1
            while j < n and ord(text[j]) == cp:
                j += 1
            count = j - i
            ex = f"U+{cp:04X} {label}" + (f" ×{count}" if count > 1 else "")
            found.append(
                self._finding(text, "invisible_unicode", "P6" if sev == "critica" else None, sev, i, j,
                              "Caractere Unicode invisível ou de formatação.", "Remova (--clean).", ex)
            )
            i = j
        for m in WORD_RE.finditer(text):
            tok = m.group(0)
            has_homo = any(ord(c) in self.homo for c in tok)
            if not has_homo:
                continue
            has_latin = any(("a" <= c.lower() <= "z") or (0x00C0 <= ord(c) <= 0x024F) for c in tok)
            if has_latin:
                found.append(
                    self._finding(text, "homoglyph", "P6", "critica", m.start(), m.end(),
                                  "Palavra mistura latim com letra cirílica ou grega.", "Troque pela letra latina (--clean).")
                )
        return found

    def clean(self, text: str) -> str:
        text = unicodedata.normalize("NFC", text)
        out = []
        n = len(text)
        homo_spans = set()
        for m in WORD_RE.finditer(text):
            tok = m.group(0)
            if any(ord(c) in self.homo for c in tok) and any(
                ("a" <= c.lower() <= "z") or (0x00C0 <= ord(c) <= 0x024F) for c in tok
            ):
                homo_spans.update(range(m.start(), m.end()))
        for i, ch in enumerate(text):
            cp = ord(ch)
            if any(a <= cp <= b for a, b, _ in self.inv_crit):
                if cp == 0x202F:
                    out.append(" ")
                continue
            if any(a <= cp <= b for a, b, _ in self.inv_drop):
                continue
            if any(a <= cp <= b for a, b, _ in self.inv_low):
                out.append(" ")
                continue
            if cp == self.zwj:
                prev = text[i - 1] if i > 0 else ""
                nxt = text[i + 1] if i + 1 < n else ""
                if not (self._is_emoji(prev) or self._is_emoji(nxt)):
                    continue
            if 0xFE00 <= cp <= 0xFE0F and i > 0 and text[i - 1].isalpha():
                continue
            if i in homo_spans and cp in self.homo:
                out.append(self.homo[cp])
                continue
            out.append(ch)
        return "".join(out)

    # ------------------------------------------------------------- analyze
    def analyze(self, text: str, lang: str = "auto", source: str | None = None, ai_all_features: bool = False) -> dict:
        text = unicodedata.normalize("NFC", text)
        masked = mask_markup(text)
        lines, kinds, paragraphs, lists = structure(masked)
        # Conteúdo: citação em bloco é fala de terceiro, fica de fora.
        content = list(masked)
        for (s, e, _), k in zip(lines, kinds):
            if k == "quote":
                _blank(content, s, e)
        content = "".join(content)

        lang = detect_lang(content) if lang == "auto" else lang
        findings = []

        sentences = []  # (start, end, kind, paragraph_index)
        for pi, p in enumerate(paragraphs):
            for a, b in split_sentences(content, p["start"], p["end"], self.abbrevs):
                sentences.append((a, b, p["kind"], pi))
        words = word_count(content)
        prose_lens = [word_count(content, a, b) for a, b, k, _ in sentences if k == "prose"]

        # ---- regras de regex
        for rule, rx in self.compiled:
            rl = rule.get("lang", "any")
            if rl != "any" and rl != lang:
                continue
            scope = rule.get("scope", "all")
            sev, rid, chk = rule["severity"], rule["id"], rule.get("check")
            msg, fix = rule.get("message", ""), rule.get("fix", "")
            if scope == "all":
                for m in rx.finditer(content):
                    if m.end() > m.start():
                        findings.append(self._finding(text, rid, chk, sev, m.start(), m.end(), msg, fix))
            elif scope in ("first_sentence", "first_sentences", "last_sentence"):
                if not sentences:
                    continue
                if scope == "first_sentence":
                    targets = sentences[:1]
                elif scope == "first_sentences":
                    targets = sentences[:2]
                else:
                    targets = sentences[-1:]
                for a, b, _, _ in targets:
                    for m in rx.finditer(content[a:b]):
                        if m.end() > m.start():
                            findings.append(self._finding(text, rid, chk, sev, a + m.start(), a + m.end(), msg, fix))
            elif scope == "sentence_count":
                need = rule.get("min_per_sentence", 2)
                for a, b, _, _ in sentences:
                    hits = {m.group(0).lower() for m in rx.finditer(content[a:b])}
                    if len(hits) >= need:
                        findings.append(self._finding(text, rid, chk, sev, a, b, msg, fix))

        # ---- P1 travessão
        if lang == "pt":
            for m in re.finditer("[—–]", content):
                i = m.start()
                ls = content.rfind("\n", 0, i) + 1
                lead = _lstrip_ws(content[ls:i])
                if lead == "" or lead[0] in "—–":
                    continue  # linha de fala de ficção: todos os travessões dela são diálogo
                a = i - 1
                while a >= 0 and content[a] == " ":
                    a -= 1
                b = i + 1
                while b < len(content) and content[b] == " ":
                    b += 1
                e = b
                while e < len(content) and content[e].isalpha():
                    e += 1
                if content[b:e].lower() in self.dialogue_verbs:
                    continue  # inserção do narrador: "— disse ela"
                if a >= 0 and b < len(content) and content[a] in "0123456789" and content[b] in "0123456789":
                    continue  # intervalo numérico
                findings.append(self._finding(text, "travessao", "P1", "critica", i, i + 1,
                                              "Travessão no corpo do texto.", "Vírgula, ponto, dois-pontos ou parênteses.",
                                              text[max(0, i - 25): i + 25]))

        # ---- P4 fecho em pergunta e pergunta retórica respondida
        if sentences:
            a, b, _, _ = sentences[-1]
            if content[a:b].rstrip(CLOSERS).endswith("?") and lang == "pt":
                findings.append(self._finding(text, "closing_question", "P4", "alta", a, b,
                                              "Fecho em pergunta retórica.", "Termine numa afirmação concreta."))
        for (a1, b1, _, p1), (a2, b2, _, p2) in zip(sentences, sentences[1:]):
            if p1 == p2 and content[a1:b1].rstrip(CLOSERS).endswith("?") and QUESTION_ANSWER.match(content[a2:b2]):
                findings.append(self._finding(text, "self_answered_question", None, "alta", a1, b2,
                                              "Pergunta retórica que o próprio texto responde.", "Afirme direto."))

        # ---- U4 tríades
        suffixes = self.rules["triad_suffixes"].get(lang, [])
        wordlist = set(self.rules["triad_words"].get(lang, []))

        def adjish(w: str) -> bool:
            lw = w.lower()
            return lw in wordlist or any(lw.endswith(s) and len(lw) > len(s) + 2 for s in suffixes)

        for m in TRIAD_RE.finditer(content):
            w1, w2, w3 = m.group(1), m.group(2), m.group(3)
            if _is_upper(w2[0]) or _is_upper(w3[0]):
                continue
            if adjish(w1) and adjish(w2) and adjish(w3):
                findings.append(self._finding(text, "adjective_triad", "U4", "media", m.start(), m.end(),
                                              "Tríade de adjetivos.", "Use um, dois ou quatro, com fato no lugar."))
        if len(lists) >= 2 and all(l["items"] == 3 for l in lists):
            s0 = lists[0]["start"]
            findings.append(self._finding(text, "all_lists_three", "U4", "media", s0, s0 + 1,
                                          f"Todas as {len(lists)} listas têm exatamente 3 itens.",
                                          "Varie o tamanho das listas.", excerpt=f"{len(lists)} listas de 3 itens"))

        # ---- U5 formatação
        bold_headers = []
        for (s, e, raw), k in zip(lines, kinds):
            if k == "heading":
                htext = HEADING_RE.sub("", raw)
                toks = [m.group(0) for m in WORD_RE.finditer(htext)]
                elig = [t for t in toks[1:] if len(t) >= 4 and not (t.isupper() and len(t) > 1)]
                caps = [t for t in elig if _is_upper(t[0])]
                if len(elig) >= 2 and len(caps) / len(elig) >= 0.75:
                    findings.append(self._finding(text, "title_case_heading", "U5", "alta", s, e,
                                                  "Título em Title Case.", "Só a primeira palavra e nomes próprios em maiúscula."))
                if any(self._is_emoji(c) for c in htext):
                    findings.append(self._finding(text, "emoji_heading", "U5", "alta", s, e,
                                                  "Emoji decorando título.", "Remova o emoji."))
            if k == "list":
                m = LIST_RE.match(raw)
                rest = _lstrip_ws(raw[m.end():])
                if rest and self._is_emoji(rest[0]):
                    findings.append(self._finding(text, "emoji_bullet", "U5", "alta", s, e,
                                                  "Emoji como marcador de lista.", "Remova o emoji."))
                if BOLD_HEADER_RE.match(raw):
                    bold_headers.append((s, e))
            elif k == "prose" and _lstrip_ws(raw) and self._is_emoji(_lstrip_ws(raw)[0]):
                stripped = _lstrip_ws(raw)
                if len(stripped) > 1 and stripped[1] in " ️":
                    findings.append(self._finding(text, "emoji_bullet", "U5", "alta", s, e,
                                                  "Emoji como marcador de linha.", "Remova o emoji."))
        if len(bold_headers) > 2:
            for s, e in bold_headers:
                findings.append(self._finding(text, "bold_header_bullets", "U5", "media", s, e,
                                              f"{len(bold_headers)} itens no padrão `- **Coisa:** frase`.",
                                              "Vire prosa, tabela ou bullet simples."))
        for p in paragraphs:
            n_bold = len(BOLD_RE.findall(masked, p["start"], p["end"]))
            if n_bold >= 3:
                findings.append(self._finding(text, "bold_spam", None, "media", p["start"], p["end"],
                                              f"{n_bold} negritos no mesmo parágrafo.", "Um destaque por seção, ou nenhum."))
        if ('"' in content) and any(q in content for q in "“”"):
            i = min(content.find(q) for q in "“”" if q in content)
            findings.append(self._finding(text, "mixed_quotes", None, "baixa", i, i + 1,
                                          "Aspas curvas misturadas com retas.", "Escolha um padrão."))

        # ---- U6 ritmo, parágrafo a parágrafo
        rh = self.rules["rhythm"]
        by_par = {}
        for a, b, k, pi in sentences:
            if k == "prose":
                by_par.setdefault(pi, []).append((a, b, word_count(content, a, b)))
        for pi in sorted(by_par):
            ss = by_par[pi]
            i = 0
            while i + rh["short_run"] <= len(ss):
                win = ss[i : i + rh["short_run"]]
                if all(w < rh["short_sentence_words"] for _, _, w in win):
                    findings.append(self._finding(text, "short_run", "U6", "media", win[0][0], win[-1][1],
                                                  f"{rh['short_run']} frases seguidas com menos de {rh['short_sentence_words']} palavras ("
                                                  + ", ".join(str(w) for _, _, w in win) + ").",
                                                  "Junte duas ou desenvolva uma."))
                    i += rh["short_run"]
                else:
                    i += 1
        if len(prose_lens) >= rh["min_sentences_for_cv"]:
            mean_w = sum(prose_lens) / len(prose_lens)
            std_w = math.sqrt(sum((x - mean_w) ** 2 for x in prose_lens) / len(prose_lens))
            if mean_w and std_w / mean_w < rh["low_cv"]:
                first = next(s for s in sentences if s[2] == "prose")
                findings.append(self._finding(text, "low_burstiness", "U6", "media", first[0], first[1],
                                              f"Frases de tamanho parecido no texto inteiro (burstiness abaixo de {rh['low_cv']}).",
                                              "Alterne: corte uma frase longa, junte duas médias, deixe uma curta onde ela pesa."))

        # ---- U2 fatos novos contra a fonte
        if source is not None:
            src = unicodedata.normalize("NFC", source)
            src_nums = {re.sub(r"[.,]", "", m.group(0)) for m in NUMBER_RE.finditer(src)}
            src_toks = {m.group(0).lower() for m in WORD_RE.finditer(src)}
            sent_starts = {a for a, _, _, _ in sentences}
            for m in NUMBER_RE.finditer(content):
                if re.sub(r"[.,]", "", m.group(0)) not in src_nums:
                    findings.append(self._finding(text, "new_number", "U2", "alta", m.start(), m.end(),
                                                  "Número que não está na fonte.", "Confirme a origem ou marque [VERIFICAR]."))
            for m in WORD_RE.finditer(content):
                tok = m.group(0)
                if not _is_upper(tok[0]) or len(tok) < 2 or m.start() in sent_starts:
                    continue
                k = m.start() - 1  # nome só no meio da frase: depois de palavra, número ou vírgula
                while k >= 0 and content[k] in " \t":
                    k -= 1
                if k < 0 or not (content[k].isalnum() or content[k] == ","):
                    continue
                if tok.lower() in PROPER_STOP or tok.lower() in src_toks:
                    continue
                findings.append(self._finding(text, "new_name", "U2", "alta", m.start(), m.end(),
                                              "Nome próprio que não está na fonte.", "Confirme a origem ou marque [VERIFICAR]."))

        findings.extend(self.scan_unicode(text))
        findings.sort(key=lambda f: (f["start"], f["end"], f["rule"]))

        # ---- status das checagens
        by_check = {}
        for f in findings:
            if f["check"]:
                by_check.setdefault(f["check"], []).append(f)
        checks = {}

        def st(cid, failed, count=None, note=""):
            checks[cid] = {"status": "fail" if failed else "pass",
                           "count": len(by_check.get(cid, [])) if count is None else count}
            if note:
                checks[cid]["note"] = note

        for cid in ("U1", "U3", "U4", "U6", "U7"):
            st(cid, bool(by_check.get(cid)))
        if source is None:
            checks["U2"] = {"status": "manual", "count": 0, "note": "passe --source para comparar com a fonte"}
        else:
            st("U2", bool(by_check.get("U2")))
        u5 = by_check.get("U5", [])
        u5_fail = any(f["rule"] != "bold_header_bullets" for f in u5) or len(bold_headers) > 2
        st("U5", u5_fail)
        checks["U8"] = {"status": "manual", "count": 0, "note": "uma entidade, um nome: exige leitura"}
        if lang == "pt":
            for cid in ("P1", "P2", "P3", "P4", "P6", "P8"):
                st(cid, bool(by_check.get(cid)))
            crutch = len(by_check.get("P5", []))
            allowed = max(1, math.ceil(words / self.rules["crutch_words_per_hit"]))
            st("P5", crutch > allowed, crutch, f"limite {allowed} para {words} palavras")
            rev = len(by_check.get("P7", []))
            st("P7", rev > self.rules["reveal_max"], rev, f"limite {self.rules['reveal_max']}")
        else:
            for cid in CHECKS_P:
                checks[cid] = {"status": "n/a", "count": 0}
            checks["P6"] = {"status": "fail" if by_check.get("P6") else "pass", "count": len(by_check.get("P6", []))}
        checks = {k: checks[k] for k in CHECKS_U + CHECKS_P}

        # ---- estilometria
        mean = sum(prose_lens) / len(prose_lens) if prose_lens else 0.0
        std = math.sqrt(sum((x - mean) ** 2 for x in prose_lens) / len(prose_lens)) if prose_lens else 0.0
        toks = [m.group(0).lower() for m in WORD_RE.finditer(content)]
        head = toks[:300]
        stats = {
            "words": words,
            "sentences": len(sentences),
            "prose_sentences": len(prose_lens),
            "paragraphs": len(paragraphs),
            "mean_sentence_words": round(mean, 3),
            "std_sentence_words": round(std, 3),
            "burstiness_cv": round(std / mean, 3) if mean else 0.0,
            "dashes": len(re.findall("[—–]", content)),
            "type_token_ratio_300": round(len(set(head)) / len(head), 3) if head else 0.0,
            "questions": content.count("?"),
            "exclamations": content.count("!"),
        }
        weighted = sum(self.weights[f["severity"]] for f in findings)
        failed = [k for k, v in checks.items() if v["status"] == "fail"]
        ai = None
        if lang == "pt" and (self.ai_model or ai_all_features):
            ai = self._ai(content, sentences, paragraphs, prose_lens, findings, ai_all_features)
        return {
            "version": self.rules["version"],
            "lang": lang,
            "pass": not failed,
            "failed_checks": failed,
            "checks": checks,
            "score": {
                "weighted": weighted,
                "per_100_words": round(weighted * 100 / max(words, 1), 3),
            },
            "stats": stats,
            "ai": ai,
            "findings": findings,
        }

    def _ai(self, content, sentences, paragraphs, prose_lens, findings, all_features=False):
        def counts(a, b):
            c = {}
            for f in findings:
                if f["start"] >= a and f["end"] <= b:  # offsets em code points, iguais aos do content
                    c[f["rule"]] = c.get(f["rule"], 0) + 1
            return c

        vocab = None if all_features else self.ai_vocab
        feats, n = ai_features(content, 0, len(content), prose_lens, counts(0, len(content)), vocab)
        if all_features:
            return {"features": feats, "words": n}
        m = self.ai_model
        if n < m["min_words"]:
            return {"score": None, "band": "curto", "words": n, "top": [], "paragraphs": []}
        score = ai_score(m, feats)
        contrib = []
        for name, w, clip in m["features"]:
            x = feats.get(name, 0.0)
            v = w * (x if x < clip else clip)
            if v > 0:
                contrib.append((v, name))
        contrib.sort(key=lambda t: (-t[0], t[1]))
        labels = m.get("labels", {})
        top = [{"feature": labels.get(name) or f'"{name[2:]}"', "weight": round(v, 3)} for v, name in contrib[:6]]
        pars = []
        for pi, p in enumerate(paragraphs):
            if p["kind"] != "prose":
                continue
            lens = [word_count(content, a, b) for a, b, k, i in sentences if i == pi and k == "prose"]
            pf, pn = ai_features(content, p["start"], p["end"], lens, counts(p["start"], p["end"]), self.ai_vocab)
            if pn >= m["min_words"]:
                pars.append({"start": p["start"], "end": p["end"], "line": content.count("\n", 0, p["start"]) + 1,
                             "words": pn, "score": round(ai_score(m, pf), 4)})
        cut = m["bands"]
        band = "alta" if score >= cut["alta"] else "média" if score >= cut["media"] else "baixa"
        return {"score": round(score, 4), "band": band, "words": n, "top": top, "paragraphs": pars}


_DEFAULT: Gate | None = None


def analyze(text: str, lang: str = "auto", source: str | None = None, rules: dict | None = None) -> dict:
    """Atalho para o pipeline: analyze(texto) -> dict."""
    global _DEFAULT
    if rules is not None:
        return Gate(rules).analyze(text, lang, source)
    if _DEFAULT is None:
        _DEFAULT = Gate()
    return _DEFAULT.analyze(text, lang, source)


SEV_PT = {"critica": "crítica", "alta": "alta", "media": "média", "baixa": "baixa"}
STATUS_PT = {"pass": "passa", "fail": "FALHA", "manual": "manual", "n/a": "n/a"}


def render(res: dict) -> str:
    st = res["stats"]
    out = [
        f"unslop_gate {res['version']} · {res['lang']} · {st['words']} palavras · {st['sentences']} frases · "
        f"burstiness {st['burstiness_cv']} · {res['score']['per_100_words']} pontos/100 palavras"
    ]
    for group in (CHECKS_U, CHECKS_P):
        out.append("   ".join(f"{c} {STATUS_PT[res['checks'][c]['status']]:<6}" for c in group).rstrip())
    if res["findings"]:
        out.append("")
        for f in res["findings"]:
            tag = f["check"] or "--"
            out.append(f"L{f['line']:<4} {tag:<3} {SEV_PT[f['severity']]:<7} {f['rule']:<22} \"{f['excerpt']}\"  {f['message']}")
    ai = res.get("ai")
    if ai:
        out.append("")
        out.extend(render_ai(ai))
    out.append("")
    out.append("resultado: passa" if res["pass"] else "resultado: FALHA em " + ", ".join(res["failed_checks"]))
    return "\n".join(out)


def render_ai(ai: dict) -> list:
    """Linhas da nota de IA (camada linear), iguais no Python e no JS."""
    if ai.get("score") is None:
        return [f"nota de IA: texto curto demais ({ai['words']} palavras)"]
    lines = [f"nota de IA {ai['score']:.2f} ({ai['band']}), no estilo dos detectores do Hugging Face"]
    if ai["top"]:
        lines.append("mais pesam: " + ", ".join(t["feature"] for t in ai["top"][:4]))
    hot = sorted((p for p in ai["paragraphs"] if p["score"] >= 0.5), key=lambda p: -p["score"])
    if hot:
        lines.append("parágrafos com nota alta: " + " · ".join(f"L{p['line']} {p['score']:.2f}" for p in hot[:5]))
    lines.append("a nota é probabilidade de estilo, não prova de autoria")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="unslop_gate", description="Verificador determinístico do unslop.")
    ap.add_argument("file", nargs="?", default="-", help="arquivo de texto ou markdown; '-' lê do stdin")
    ap.add_argument("--lang", choices=["auto", "pt", "en"], default="auto")
    ap.add_argument("--source", help="texto original ou brief, liga a checagem U2")
    ap.add_argument("--rules", help="rules.json alternativo")
    ap.add_argument("--json", action="store_true", help="saída em JSON")
    ap.add_argument("--clean", action="store_true", help="imprime o texto sem Unicode invisível e sem homoglyphs")
    ap.add_argument("--ai-model", help="ai_model.json alternativo; 'none' desliga a nota de IA")
    args = ap.parse_args(argv)
    try:
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        source = Path(args.source).read_text(encoding="utf-8") if args.source else None
        ai_model = None
        if args.ai_model == "none":
            ai_model = {}
        elif args.ai_model:
            ai_model = json.loads(Path(args.ai_model).read_text(encoding="utf-8"))
        gate = Gate(load_rules(args.rules) if args.rules else None, ai_model)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"unslop_gate: {exc}", file=sys.stderr)
        return 2
    if args.clean:
        sys.stdout.write(gate.clean(text))
        return 0
    res = gate.analyze(text, args.lang, source)
    print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else render(res))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
