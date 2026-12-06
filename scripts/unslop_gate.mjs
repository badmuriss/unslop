// unslop_gate.mjs: versão JS do verificador determinístico do unslop.
//
// Mesmo comportamento de unslop_gate.py, lendo o mesmo rules.json. Roda no
// navegador (passe as regras em createGate(rules)) e no Node como CLI:
//
//   node unslop_gate.mjs texto.md [--json] [--lang pt|en|auto] [--source original.md] [--clean]
//
// Offsets dos achados saem em code points, iguais aos do Python.

const CHECKS_U = ["U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8"];
const CHECKS_P = ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"];

const WS = new Set(
  " \t\n\r\f\v                 　"
);
const OPENERS = new Set("\"'“‘«(—–-[¿¡*_");
const CLOSERS = new Set("\"'”’»)]*_");

const PT_HINTS = new Set(
  "de que não uma um para com os do da em é se na no mais por como mas foi ao das tem seu sua ou ser quando muito nos já está também isso ela entre sem mesmo você são pra".split(" ")
);
const EN_HINTS = new Set(
  "the of and to in is that it for was on with be at by this have from or an are not but what all were when we there can your which their if will would has been more".split(" ")
);
const PROPER_STOP = new Set(
  "eu ele ela nós eles elas você vocês o a os as um uma de da do em no na e mas se que para por com i you he she we they the a an in on of and but if".split(" ")
);

const B = "(?:(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])|(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_]))";

function compile(pattern, flags = "i", global = true) {
  let p = pattern.replaceAll("{L}", "\\p{L}").replaceAll("{W}", "[\\p{L}\\p{N}]");
  p = p.replace(/\\b/g, B);
  return new RegExp(p, "u" + (flags.includes("i") ? "i" : "") + (global ? "g" : ""));
}

const WORD_RE = compile("{W}+(?:['’-]{W}+)*", "");
const NUMBER_RE = /[0-9]+(?:[.,][0-9]+)*/g;
const TRIAD_RE = compile("(?<!{W})({L}+), ({L}+),? (?:e|ou|and|or) ({L}+)(?!{W})", "");
const QUESTION_ANSWER = compile("^(?:sim|não|nao|a resposta|claro|depende|yes|no|the answer)\\b", "i", false);
const HEADING_RE = /^[ ]{0,3}#{1,6}[ \t]+/;
const LIST_RE = /^[ \t]*(?:[-*+]|[0-9]+[.)])[ \t]+/;
const TABLE_RE = /^[ \t]*\|/;
const QUOTE_RE = /^[ \t]*>/;
const HR_RE = /^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$/;
const BOLD_HEADER_RE = /^[ \t]*(?:[-*+]|[0-9]+[.)])[ \t]+\*\*[^*\n]{1,60}?(?::\*\*|\*\*[ \t]*:)/;
const BOLD_RE = /\*\*[^*\n]+\*\*/g;
const SENT_END_RE = /[.!?…]+["'”’»)\]]*/g;

const isUpper = (c) => /^\p{Lu}/u.test(c);
const isAlnum = (c) => /^[\p{L}\p{N}]/u.test(c);
const isAlpha = (c) => /^\p{L}/u.test(c);
const isUpperStr = (s) => /\p{Lu}/u.test(s) && !/[\p{Ll}\p{Lt}]/u.test(s);
const cpLen = (s) => Array.from(s).length;
const firstCp = (s) => (s.length ? String.fromCodePoint(s.codePointAt(0)) : "");

function lstripWs(s) {
  let i = 0;
  while (i < s.length && WS.has(s[i])) i++;
  return s.slice(i);
}

function rstripSet(s, set) {
  let e = s.length;
  while (e > 0 && set.has(s[e - 1])) e--;
  return s.slice(0, e);
}

function normWs(s) {
  let out = "";
  for (const c of s) out += WS.has(c) ? " " : c;
  return out.split(" ").filter(Boolean).join(" ");
}

function* findAll(rx, s, offset = 0) {
  rx.lastIndex = 0;
  for (const m of s.matchAll(rx)) yield { start: m.index + offset, end: m.index + m[0].length + offset, m };
}

function blank(chars, start, end) {
  for (let i = start; i < end; i++) if (chars[i] !== "\n") chars[i] = " ";
}

export function maskMarkup(text) {
  const chars = text.split("");
  const steps = [/```[\s\S]*?(?:```|$)/g, /<!--[\s\S]*?(?:-->|$)/g, /`[^`\n]+`/g, /https?:\/\/[^\s)>\]]+/g];
  for (const rx of steps) {
    const cur = chars.join("");
    for (const { start, end } of findAll(rx, cur)) blank(chars, start, end);
  }
  return chars.join("");
}

function lines(text) {
  const out = [];
  let pos = 0;
  for (const raw of text.split("\n")) {
    out.push([pos, pos + raw.length, raw]);
    pos += raw.length + 1;
  }
  return out;
}

function kindOf(line) {
  if (lstripWs(line) === "") return "blank";
  if (HR_RE.test(line)) return "hr";
  if (HEADING_RE.test(line)) return "heading";
  if (QUOTE_RE.test(line)) return "quote";
  if (TABLE_RE.test(line)) return "table";
  if (LIST_RE.test(line)) return "list";
  return "prose";
}

function structure(masked) {
  const ls = lines(masked);
  const kinds = ls.map((l) => kindOf(l[2]));
  const paragraphs = [];
  const lists = [];
  let cur = null;
  let curList = null;
  let prev = "blank";
  ls.forEach(([s, e, raw], idx) => {
    const k = kinds[idx];
    if (k === "list") {
      const m = raw.match(LIST_RE);
      cur = { kind: "list", start: s + m[0].length, end: e };
      paragraphs.push(cur);
      if (curList === null) {
        curList = { items: 0, start: s };
        lists.push(curList);
      }
      curList.items += 1;
      prev = "list";
    } else if (k === "prose") {
      if (cur !== null && prev === "list" && (raw[0] === " " || raw[0] === "\t")) {
        cur.end = e;
      } else if (cur !== null && prev === "prose") {
        cur.end = e;
      } else {
        cur = { kind: "prose", start: s, end: e };
        paragraphs.push(cur);
        curList = null;
        prev = "prose";
      }
    } else if (k === "blank") {
      cur = null;
      prev = "blank";
    } else {
      cur = null;
      curList = null;
      prev = k;
    }
  });
  return { ls, kinds, paragraphs, lists };
}

function wordCount(text, a = 0, b = text.length) {
  let n = 0;
  for (const _ of findAll(WORD_RE, text.slice(a, b))) n++;
  return n;
}

function hasWord(text, a, b) {
  WORD_RE.lastIndex = 0;
  const ok = WORD_RE.test(text.slice(a, b));
  WORD_RE.lastIndex = 0;
  return ok;
}

function splitSentences(masked, start, end, abbrevs) {
  const out = [];
  let i = start;
  while (i < end && WS.has(masked[i])) i++;
  let s0 = i;
  const seg = masked.slice(start, end);
  for (const { start: ms, end: me, m } of findAll(SENT_END_RE, seg, start)) {
    const e = me;
    if (e < end && !WS.has(masked[e])) continue;
    let j = e;
    while (j < end && WS.has(masked[j])) j++;
    if (j < end) {
      const nc = String.fromCodePoint(masked.codePointAt(j));
      if (!(isUpper(nc) || "0123456789".includes(nc) || OPENERS.has(nc))) continue;
    }
    const punct = rstripSet(m[0], CLOSERS);
    if (punct === ".") {
      let w = ms;
      while (w > start && (isAlnum(masked[w - 1]) || masked[w - 1] === ".")) w--;
      const tok = masked.slice(w, ms).toLowerCase();
      if (abbrevs.has(tok)) continue;
      if (cpLen(tok) === 1 && isAlpha(tok) && isUpper(masked[w])) continue;
    }
    if (ms >= s0) out.push([s0, e]);
    s0 = j;
  }
  if (s0 < end) {
    let e = end;
    while (e > s0 && WS.has(masked[e - 1])) e--;
    if (e > s0) out.push([s0, e]);
  }
  return out.filter(([a, b]) => hasWord(masked, a, b));
}

export function detectLang(text) {
  let pt = 0;
  let en = 0;
  for (const { m } of findAll(WORD_RE, text)) {
    const t = m[0].toLowerCase();
    if (PT_HINTS.has(t)) pt++;
    if (EN_HINTS.has(t)) en++;
  }
  return en > pt ? "en" : "pt";
}

const hexRange = (r) => [parseInt(r[0], 16), parseInt(r[1], 16), r[2] || ""];
const round3 = (x) => Math.round(x * 1000) / 1000;
const round4 = (x) => Math.round(x * 10000) / 10000;
const QUOTE_CHARS = "\"“”«»";

// Features da camada linear para content[a:b]. vocab=null devolve todas (modo de treino).
export function aiFeatures(content, a, b, sentLens, ruleCounts, vocab = null) {
  const seg = content.slice(a, b);
  const toks = [];
  for (const { m } of findAll(WORD_RE, seg)) toks.push(m[0].toLowerCase());
  const n = toks.length;
  if (n === 0) return [{}, 0];
  const per = 100 / n;
  const f = {};
  const counts = new Map();
  for (let i = 0; i < n; i++) {
    counts.set(toks[i], (counts.get(toks[i]) ?? 0) + 1);
    if (i + 1 < n) {
      const bg = toks[i] + " " + toks[i + 1];
      counts.set(bg, (counts.get(bg) ?? 0) + 1);
    }
  }
  for (const [k, c] of counts) if (vocab === null || vocab.has("w:" + k)) f["w:" + k] = c * per;
  if (sentLens.length) {
    const mean = sentLens.reduce((x, y) => x + y, 0) / sentLens.length;
    f["s:sent_mean"] = mean;
    if (sentLens.length >= 2 && mean) {
      f["s:sent_cv"] = Math.sqrt(sentLens.reduce((x, y) => x + (y - mean) ** 2, 0) / sentLens.length) / mean;
    }
  }
  let totalLen = 0;
  let long = 0;
  for (const t of toks) {
    const L = Array.from(t).length;
    totalLen += L;
    if (L >= 10) long++;
  }
  f["s:word_len"] = totalLen / n;
  f["s:long_words"] = long * per;
  const head = toks.slice(0, 300);
  f["s:ttr"] = new Set(head).size / head.length;
  for (const [name, chars] of [["p:comma", ","], ["p:semicolon", ";"], ["p:colon", ":"], ["p:paren", "("],
    ["p:quote", QUOTE_CHARS], ["p:dash", "—–"], ["p:question", "?"], ["p:exclam", "!"]]) {
    let c = 0;
    for (const ch of seg) if (chars.includes(ch)) c++;
    if (c) f[name] = c * per;
  }
  const nd = (seg.match(NUMBER_RE) ?? []).length;
  if (nd) f["p:number"] = nd * per;
  for (const [rid, c] of Object.entries(ruleCounts)) f["r:" + rid] = c * per;
  return [f, n];
}

export function aiScore(model, f) {
  let z = model.bias;
  for (const [name, w, clip] of model.features) {
    const x = f[name] ?? 0;
    z += w * (x < clip ? x : clip);
  }
  if (z >= 0) return 1 / (1 + Math.exp(-z));
  const e = Math.exp(z);
  return e / (1 + e);
}

export function createGate(rules, aiModel = null) {
  if (!rules) throw new Error("createGate precisa do rules.json");
  const aiVocab = aiModel ? new Set(aiModel.features.map(([name]) => name)) : new Set();
  const weights = rules.severity_weights;
  const abbrevs = new Set(rules.abbreviations);
  const dialogueVerbs = new Set(rules.dialogue_verbs ?? []);
  const compiled = rules.rules.map((r) => [r, compile(r.pattern, r.flags ?? "i")]);
  const invCrit = rules.invisible.critica.map(hexRange);
  const invDrop = (rules.invisible.baixa_remove ?? []).map(hexRange);
  const invLow = rules.invisible.baixa.map(hexRange).concat(invDrop);
  const zwj = parseInt(rules.invisible.zwj, 16);
  const emoji = rules.emoji_ranges.map(([a, b]) => [parseInt(a, 16), parseInt(b, 16)]);
  const homo = new Map(Object.entries(rules.homoglyphs).map(([k, v]) => [parseInt(k, 16), v]));

  const isEmoji = (ch) => {
    if (!ch) return false;
    const cp = ch.codePointAt(0);
    return emoji.some(([a, b]) => a <= cp && cp <= b);
  };
  const isLatin = (c) => {
    const l = c.toLowerCase();
    const cp = c.codePointAt(0);
    return (l >= "a" && l <= "z") || (cp >= 0xc0 && cp <= 0x24f);
  };
  const prevChar = (text, i) => {
    if (i <= 0) return "";
    const lo = text.charCodeAt(i - 1);
    if (lo >= 0xdc00 && lo <= 0xdfff && i >= 2) return String.fromCodePoint(text.codePointAt(i - 2));
    return text[i - 1];
  };
  const charAt = (text, i) => (i < text.length ? String.fromCodePoint(text.codePointAt(i)) : "");

  function isHomoToken(tok) {
    const cps = Array.from(tok);
    return cps.some((c) => homo.has(c.codePointAt(0))) && cps.some(isLatin);
  }

  function scanUnicode(text, mk) {
    const found = [];
    const n = text.length;
    let i = 0;
    while (i < n) {
      const cp = text.codePointAt(i);
      const size = cp > 0xffff ? 2 : 1;
      let label = null;
      let sev = null;
      for (const [a, b, name] of invCrit) if (a <= cp && cp <= b) { label = name; sev = "critica"; break; }
      if (label === null) for (const [a, b, name] of invLow) if (a <= cp && cp <= b) { label = name; sev = "baixa"; break; }
      if (label === null && cp === zwj) {
        if (!(isEmoji(prevChar(text, i)) || isEmoji(charAt(text, i + size)))) { label = "zero width joiner fora de emoji"; sev = "critica"; }
      }
      if (label === null && cp >= 0xfe00 && cp <= 0xfe0f) {
        const p = prevChar(text, i);
        if (p && isAlpha(p)) { label = "seletor de variação após letra"; sev = "critica"; }
      }
      if (label === null) { i += size; continue; }
      let j = i + size;
      let count = 1;
      while (j < n && text.codePointAt(j) === cp) { j += size; count++; }
      const ex = `U+${cp.toString(16).toUpperCase().padStart(4, "0")} ${label}` + (count > 1 ? ` ×${count}` : "");
      found.push(mk("invisible_unicode", sev === "critica" ? "P6" : null, sev, i, j,
        "Caractere Unicode invisível ou de formatação.", "Remova (--clean).", ex));
      i = j;
    }
    for (const { start, end, m } of findAll(WORD_RE, text)) {
      if (isHomoToken(m[0])) {
        found.push(mk("homoglyph", "P6", "critica", start, end,
          "Palavra mistura latim com letra cirílica ou grega.", "Troque pela letra latina (--clean)."));
      }
    }
    return found;
  }

  function clean(input) {
    const text = input.normalize("NFC");
    const homoIdx = new Set();
    for (const { start, end, m } of findAll(WORD_RE, text)) {
      if (isHomoToken(m[0])) for (let k = start; k < end; k++) homoIdx.add(k);
    }
    let out = "";
    let i = 0;
    while (i < text.length) {
      const cp = text.codePointAt(i);
      const size = cp > 0xffff ? 2 : 1;
      const ch = String.fromCodePoint(cp);
      if (invCrit.some(([a, b]) => a <= cp && cp <= b)) {
        if (cp === 0x202f) out += " ";
      } else if (invDrop.some(([a, b]) => a <= cp && cp <= b)) {
        // remove
      } else if (invLow.some(([a, b]) => a <= cp && cp <= b)) {
        out += " ";
      } else if (cp === zwj && !(isEmoji(prevChar(text, i)) || isEmoji(charAt(text, i + size)))) {
        // remove
      } else if (cp >= 0xfe00 && cp <= 0xfe0f && i > 0 && isAlpha(prevChar(text, i))) {
        // remove
      } else if (homoIdx.has(i) && homo.has(cp)) {
        out += homo.get(cp);
      } else {
        out += ch;
      }
      i += size;
    }
    return out;
  }

  function analyze(input, opts = {}) {
    const text = input.normalize("NFC");
    const source = opts.source ?? null;
    const masked = maskMarkup(text);
    const { ls, kinds, paragraphs, lists } = structure(masked);
    const cc = masked.split("");
    ls.forEach(([s, e], idx) => { if (kinds[idx] === "quote") blank(cc, s, e); });
    const content = cc.join("");
    const lang = !opts.lang || opts.lang === "auto" ? detectLang(content) : opts.lang;

    // mapa de offsets UTF-16 -> code points
    const u2c = new Int32Array(text.length + 1);
    {
      let c = 0;
      for (let i = 0; i < text.length; i++) {
        u2c[i] = c;
        const code = text.charCodeAt(i);
        if (!(code >= 0xd800 && code <= 0xdbff && i + 1 < text.length)) c++;
      }
      u2c[text.length] = c;
    }
    const cps = Array.from(text);

    const mk = (rule, check, severity, start, end, message, fix = "", excerpt = null) => {
      let ex = excerpt !== null ? excerpt : text.slice(start, end);
      ex = normWs(ex);
      if (cpLen(ex) > 80) ex = Array.from(ex).slice(0, 79).join("") + "…";
      let line = 1;
      for (let k = 0; k < start; k++) if (text.charCodeAt(k) === 10) line++;
      return { rule, check, severity, start, end, line, excerpt: ex, message, fix };
    };

    const findings = [];
    const sentences = [];
    paragraphs.forEach((p, pi) => {
      for (const [a, b] of splitSentences(content, p.start, p.end, abbrevs)) sentences.push([a, b, p.kind, pi]);
    });
    const words = wordCount(content);
    const proseLens = sentences.filter((s) => s[2] === "prose").map(([a, b]) => wordCount(content, a, b));

    for (const [rule, rx] of compiled) {
      const rl = rule.lang ?? "any";
      if (rl !== "any" && rl !== lang) continue;
      const scope = rule.scope ?? "all";
      const sev = rule.severity;
      const chk = rule.check ?? null;
      const msg = rule.message ?? "";
      const fix = rule.fix ?? "";
      if (scope === "all") {
        for (const { start, end } of findAll(rx, content)) if (end > start) findings.push(mk(rule.id, chk, sev, start, end, msg, fix));
      } else if (scope === "first_sentence" || scope === "first_sentences" || scope === "last_sentence") {
        if (!sentences.length) continue;
        const targets = scope === "first_sentence" ? sentences.slice(0, 1) : scope === "first_sentences" ? sentences.slice(0, 2) : sentences.slice(-1);
        for (const [a, b] of targets) {
          for (const { start, end } of findAll(rx, content.slice(a, b), a)) if (end > start) findings.push(mk(rule.id, chk, sev, start, end, msg, fix));
        }
      } else if (scope === "sentence_count") {
        const need = rule.min_per_sentence ?? 2;
        for (const [a, b] of sentences) {
          const hits = new Set();
          for (const { m } of findAll(rx, content.slice(a, b))) hits.add(m[0].toLowerCase());
          if (hits.size >= need) findings.push(mk(rule.id, chk, sev, a, b, msg, fix));
        }
      }
    }

    // P1 travessão
    if (lang === "pt") {
      for (const { start: i } of findAll(/[—–]/g, content)) {
        const lsIdx = content.lastIndexOf("\n", i - 1) + 1;
        const lead = lstripWs(content.slice(lsIdx, i));
        if (lead === "" || "—–".includes(lead[0])) continue;
        let a = i - 1;
        while (a >= 0 && content[a] === " ") a--;
        let b = i + 1;
        while (b < content.length && content[b] === " ") b++;
        let e = b;
        while (e < content.length && isAlpha(content[e])) e++;
        if (dialogueVerbs.has(content.slice(b, e).toLowerCase())) continue;
        if (a >= 0 && b < content.length && "0123456789".includes(content[a]) && "0123456789".includes(content[b])) continue;
        const ci = u2c[i];
        findings.push(mk("travessao", "P1", "critica", i, i + 1, "Travessão no corpo do texto.",
          "Vírgula, ponto, dois-pontos ou parênteses.", cps.slice(Math.max(0, ci - 25), ci + 25).join("")));
      }
    }

    // P4 fecho em pergunta e pergunta retórica respondida
    if (sentences.length) {
      const [a, b] = sentences[sentences.length - 1];
      if (rstripSet(content.slice(a, b), CLOSERS).endsWith("?") && lang === "pt") {
        findings.push(mk("closing_question", "P4", "alta", a, b, "Fecho em pergunta retórica.", "Termine numa afirmação concreta."));
      }
    }
    for (let k = 0; k + 1 < sentences.length; k++) {
      const [a1, b1, , p1] = sentences[k];
      const [a2, b2, , p2] = sentences[k + 1];
      if (p1 === p2 && rstripSet(content.slice(a1, b1), CLOSERS).endsWith("?") && QUESTION_ANSWER.test(content.slice(a2, b2))) {
        findings.push(mk("self_answered_question", null, "alta", a1, b2, "Pergunta retórica que o próprio texto responde.", "Afirme direto."));
      }
    }

    // U4 tríades
    const suffixes = rules.triad_suffixes[lang] ?? [];
    const wordlist = new Set(rules.triad_words[lang] ?? []);
    const adjish = (w) => {
      const lw = w.toLowerCase();
      return wordlist.has(lw) || suffixes.some((s) => lw.endsWith(s) && cpLen(lw) > cpLen(s) + 2);
    };
    for (const { start, end, m } of findAll(TRIAD_RE, content)) {
      const [w1, w2, w3] = [m[1], m[2], m[3]];
      if (isUpper(firstCp(w2)) || isUpper(firstCp(w3))) continue;
      if (adjish(w1) && adjish(w2) && adjish(w3)) {
        findings.push(mk("adjective_triad", "U4", "media", start, end, "Tríade de adjetivos.", "Use um, dois ou quatro, com fato no lugar."));
      }
    }
    if (lists.length >= 2 && lists.every((l) => l.items === 3)) {
      const s0 = lists[0].start;
      findings.push(mk("all_lists_three", "U4", "media", s0, s0 + 1, `Todas as ${lists.length} listas têm exatamente 3 itens.`,
        "Varie o tamanho das listas.", `${lists.length} listas de 3 itens`));
    }

    // U5 formatação
    const boldHeaders = [];
    ls.forEach(([s, e, raw], idx) => {
      const k = kinds[idx];
      if (k === "heading") {
        const htext = raw.replace(HEADING_RE, "");
        const toks = [...findAll(WORD_RE, htext)].map((x) => x.m[0]);
        const elig = toks.slice(1).filter((t) => cpLen(t) >= 4 && !(isUpperStr(t) && cpLen(t) > 1));
        const caps = elig.filter((t) => isUpper(firstCp(t)));
        if (elig.length >= 2 && caps.length / elig.length >= 0.75) {
          findings.push(mk("title_case_heading", "U5", "alta", s, e, "Título em Title Case.", "Só a primeira palavra e nomes próprios em maiúscula."));
        }
        if (Array.from(htext).some(isEmoji)) {
          findings.push(mk("emoji_heading", "U5", "alta", s, e, "Emoji decorando título.", "Remova o emoji."));
        }
      }
      if (k === "list") {
        const m = raw.match(LIST_RE);
        const rest = lstripWs(raw.slice(m[0].length));
        if (rest && isEmoji(firstCp(rest))) {
          findings.push(mk("emoji_bullet", "U5", "alta", s, e, "Emoji como marcador de lista.", "Remova o emoji."));
        }
        if (BOLD_HEADER_RE.test(raw)) boldHeaders.push([s, e]);
      } else if (k === "prose" && lstripWs(raw) && isEmoji(firstCp(lstripWs(raw)))) {
        const st = Array.from(lstripWs(raw));
        if (st.length > 1 && (st[1] === " " || st[1] === "️")) {
          findings.push(mk("emoji_bullet", "U5", "alta", s, e, "Emoji como marcador de linha.", "Remova o emoji."));
        }
      }
    });
    if (boldHeaders.length > 2) {
      for (const [s, e] of boldHeaders) {
        findings.push(mk("bold_header_bullets", "U5", "media", s, e, `${boldHeaders.length} itens no padrão \`- **Coisa:** frase\`.`,
          "Vire prosa, tabela ou bullet simples."));
      }
    }
    for (const p of paragraphs) {
      const nBold = [...findAll(BOLD_RE, masked.slice(p.start, p.end))].length;
      if (nBold >= 3) findings.push(mk("bold_spam", null, "media", p.start, p.end, `${nBold} negritos no mesmo parágrafo.`, "Um destaque por seção, ou nenhum."));
    }
    if (content.includes('"') && (content.includes("“") || content.includes("”"))) {
      const idxs = ["“", "”"].filter((q) => content.includes(q)).map((q) => content.indexOf(q));
      const i = Math.min(...idxs);
      findings.push(mk("mixed_quotes", null, "baixa", i, i + 1, "Aspas curvas misturadas com retas.", "Escolha um padrão."));
    }

    // U6 ritmo
    const rh = rules.rhythm;
    const byPar = new Map();
    for (const [a, b, k, pi] of sentences) {
      if (k !== "prose") continue;
      if (!byPar.has(pi)) byPar.set(pi, []);
      byPar.get(pi).push([a, b, wordCount(content, a, b)]);
    }
    for (const pi of [...byPar.keys()].sort((x, y) => x - y)) {
      const ss = byPar.get(pi);
      let i = 0;
      while (i + rh.short_run <= ss.length) {
        const win = ss.slice(i, i + rh.short_run);
        if (win.every(([, , w]) => w < rh.short_sentence_words)) {
          findings.push(mk("short_run", "U6", "media", win[0][0], win[win.length - 1][1],
            `${rh.short_run} frases seguidas com menos de ${rh.short_sentence_words} palavras (` + win.map((x) => x[2]).join(", ") + ").",
            "Junte duas ou desenvolva uma."));
          i += rh.short_run;
        } else i++;
      }
    }
    if (proseLens.length >= rh.min_sentences_for_cv) {
      const meanW = proseLens.reduce((x, y) => x + y, 0) / proseLens.length;
      const stdW = Math.sqrt(proseLens.reduce((x, y) => x + (y - meanW) ** 2, 0) / proseLens.length);
      if (meanW && stdW / meanW < rh.low_cv) {
        const first = sentences.find((x) => x[2] === "prose");
        findings.push(mk("low_burstiness", "U6", "media", first[0], first[1],
          `Frases de tamanho parecido no texto inteiro (burstiness abaixo de ${rh.low_cv}).`,
          "Alterne: corte uma frase longa, junte duas médias, deixe uma curta onde ela pesa."));
      }
    }

    // U2 fatos novos contra a fonte
    if (source !== null) {
      const src = source.normalize("NFC");
      const srcNums = new Set([...findAll(NUMBER_RE, src)].map((x) => x.m[0].replace(/[.,]/g, "")));
      const srcToks = new Set([...findAll(WORD_RE, src)].map((x) => x.m[0].toLowerCase()));
      const sentStarts = new Set(sentences.map((s) => s[0]));
      for (const { start, end, m } of findAll(NUMBER_RE, content)) {
        if (!srcNums.has(m[0].replace(/[.,]/g, ""))) {
          findings.push(mk("new_number", "U2", "alta", start, end, "Número que não está na fonte.", "Confirme a origem ou marque [VERIFICAR]."));
        }
      }
      for (const { start, end, m } of findAll(WORD_RE, content)) {
        const tok = m[0];
        if (!isUpper(firstCp(tok)) || cpLen(tok) < 2 || sentStarts.has(start)) continue;
        let k = start - 1;
        while (k >= 0 && (content[k] === " " || content[k] === "\t")) k--;
        if (k < 0 || !(/^[\p{L}\p{N}]/u.test(content[k]) || content[k] === ",")) continue; // nome só no meio da frase
        if (PROPER_STOP.has(tok.toLowerCase()) || srcToks.has(tok.toLowerCase())) continue;
        findings.push(mk("new_name", "U2", "alta", start, end, "Nome próprio que não está na fonte.", "Confirme a origem ou marque [VERIFICAR]."));
      }
    }

    findings.push(...scanUnicode(text, mk));
    for (const f of findings) { f.start = u2c[f.start]; f.end = u2c[f.end]; }
    findings.sort((x, y) => x.start - y.start || x.end - y.end || (x.rule < y.rule ? -1 : x.rule > y.rule ? 1 : 0));

    // status das checagens
    const byCheck = {};
    for (const f of findings) if (f.check) (byCheck[f.check] ??= []).push(f);
    const checks = {};
    const st = (cid, failed, count = null, note = "") => {
      checks[cid] = { status: failed ? "fail" : "pass", count: count === null ? (byCheck[cid] ?? []).length : count };
      if (note) checks[cid].note = note;
    };
    for (const cid of ["U1", "U3", "U4", "U6", "U7"]) st(cid, Boolean(byCheck[cid]?.length));
    if (source === null) checks.U2 = { status: "manual", count: 0, note: "passe --source para comparar com a fonte" };
    else st("U2", Boolean(byCheck.U2?.length));
    const u5 = byCheck.U5 ?? [];
    st("U5", u5.some((f) => f.rule !== "bold_header_bullets") || boldHeaders.length > 2);
    checks.U8 = { status: "manual", count: 0, note: "uma entidade, um nome: exige leitura" };
    if (lang === "pt") {
      for (const cid of ["P1", "P2", "P3", "P4", "P6", "P8"]) st(cid, Boolean(byCheck[cid]?.length));
      const crutch = (byCheck.P5 ?? []).length;
      const allowed = Math.max(1, Math.ceil(words / rules.crutch_words_per_hit));
      st("P5", crutch > allowed, crutch, `limite ${allowed} para ${words} palavras`);
      const rev = (byCheck.P7 ?? []).length;
      st("P7", rev > rules.reveal_max, rev, `limite ${rules.reveal_max}`);
    } else {
      for (const cid of CHECKS_P) checks[cid] = { status: "n/a", count: 0 };
      checks.P6 = { status: byCheck.P6?.length ? "fail" : "pass", count: (byCheck.P6 ?? []).length };
    }
    const ordered = {};
    for (const k of [...CHECKS_U, ...CHECKS_P]) ordered[k] = checks[k];

    // estilometria
    const mean = proseLens.length ? proseLens.reduce((x, y) => x + y, 0) / proseLens.length : 0;
    const std = proseLens.length ? Math.sqrt(proseLens.reduce((x, y) => x + (y - mean) ** 2, 0) / proseLens.length) : 0;
    const toks = [...findAll(WORD_RE, content)].map((x) => x.m[0].toLowerCase());
    const head = toks.slice(0, 300);
    const stats = {
      words,
      sentences: sentences.length,
      prose_sentences: proseLens.length,
      paragraphs: paragraphs.length,
      mean_sentence_words: round3(mean),
      std_sentence_words: round3(std),
      burstiness_cv: mean ? round3(std / mean) : 0,
      dashes: (content.match(/[—–]/g) ?? []).length,
      type_token_ratio_300: head.length ? round3(new Set(head).size / head.length) : 0,
      questions: content.split("?").length - 1,
      exclamations: content.split("!").length - 1,
    };
    const weighted = findings.reduce((acc, f) => acc + weights[f.severity], 0);
    const failed = Object.entries(ordered).filter(([, v]) => v.status === "fail").map(([k]) => k);
    let ai = null;
    if (lang === "pt" && (aiModel || opts.aiAllFeatures)) {
      // achados já estão em code points; fronteiras do content passam pelo mesmo mapa
      const counts = (a, b) => {
        const ca = u2c[a];
        const cb = u2c[b];
        const c = {};
        for (const f of findings) if (f.start >= ca && f.end <= cb) c[f.rule] = (c[f.rule] ?? 0) + 1;
        return c;
      };
      const vocab = opts.aiAllFeatures ? null : aiVocab;
      const [feats, n] = aiFeatures(content, 0, content.length, proseLens, counts(0, content.length), vocab);
      if (opts.aiAllFeatures) ai = { features: feats, words: n };
      else if (n < aiModel.min_words) ai = { score: null, band: "curto", words: n, top: [], paragraphs: [] };
      else {
        const score = aiScore(aiModel, feats);
        const contrib = [];
        for (const [name, w, clip] of aiModel.features) {
          const x = feats[name] ?? 0;
          const v = w * (x < clip ? x : clip);
          if (v > 0) contrib.push([v, name]);
        }
        contrib.sort((x, y) => y[0] - x[0] || (x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0));
        const labels = aiModel.labels ?? {};
        const top = contrib.slice(0, 6).map(([v, name]) => ({ feature: labels[name] || `"${name.slice(2)}"`, weight: round3(v) }));
        const pars = [];
        paragraphs.forEach((p, pi) => {
          if (p.kind !== "prose") return;
          const lens = sentences.filter((x) => x[3] === pi && x[2] === "prose").map(([a, b]) => wordCount(content, a, b));
          const [pf, pn] = aiFeatures(content, p.start, p.end, lens, counts(p.start, p.end), aiVocab);
          if (pn >= aiModel.min_words) {
            pars.push({ start: u2c[p.start], end: u2c[p.end], line: content.slice(0, p.start).split("\n").length,
              words: pn, score: round4(aiScore(aiModel, pf)) });
          }
        });
        const cut = aiModel.bands;
        const band = score >= cut.alta ? "alta" : score >= cut.media ? "média" : "baixa";
        ai = { score: round4(score), band, words: n, top, paragraphs: pars };
      }
    }
    return {
      version: rules.version,
      lang,
      pass: failed.length === 0,
      failed_checks: failed,
      checks: ordered,
      score: { weighted, per_100_words: round3((weighted * 100) / Math.max(words, 1)) },
      stats,
      ai,
      findings,
    };
  }

  return { analyze, clean, scanUnicode };
}

const SEV_PT = { critica: "crítica", alta: "alta", media: "média", baixa: "baixa" };
const STATUS_PT = { pass: "passa", fail: "FALHA", manual: "manual", "n/a": "n/a" };

export function render(res) {
  const s = res.stats;
  const out = [
    `unslop_gate ${res.version} · ${res.lang} · ${s.words} palavras · ${s.sentences} frases · burstiness ${s.burstiness_cv} · ${res.score.per_100_words} pontos/100 palavras`,
  ];
  for (const group of [CHECKS_U, CHECKS_P]) {
    out.push(group.map((c) => `${c} ${STATUS_PT[res.checks[c].status].padEnd(6)}`).join("   ").trimEnd());
  }
  if (res.findings.length) {
    out.push("");
    for (const f of res.findings) {
      out.push(`L${String(f.line).padEnd(4)} ${(f.check ?? "--").padEnd(3)} ${SEV_PT[f.severity].padEnd(7)} ${f.rule.padEnd(22)} "${f.excerpt}"  ${f.message}`);
    }
  }
  if (res.ai) {
    out.push("");
    out.push(...renderAi(res.ai));
  }
  out.push("");
  out.push(res.pass ? "resultado: passa" : "resultado: FALHA em " + res.failed_checks.join(", "));
  return out.join("\n");
}

// Linhas da nota de IA (camada linear), iguais no Python e no JS.
export function renderAi(ai) {
  if (ai.score === null) return [`nota de IA: texto curto demais (${ai.words} palavras)`];
  const lines = [`nota de IA ${ai.score.toFixed(2)} (${ai.band}), no estilo dos detectores do Hugging Face`];
  if (ai.top.length) lines.push("mais pesam: " + ai.top.slice(0, 4).map((t) => t.feature).join(", "));
  const hot = ai.paragraphs.filter((p) => p.score >= 0.5).sort((x, y) => y.score - x.score);
  if (hot.length) lines.push("parágrafos com nota alta: " + hot.slice(0, 5).map((p) => `L${p.line} ${p.score.toFixed(2)}`).join(" · "));
  lines.push("a nota é probabilidade de estilo, não prova de autoria");
  return lines;
}

async function cli() {
  const { readFileSync } = await import("node:fs");
  const args = process.argv.slice(2);
  const opt = { json: false, clean: false, lang: "auto", source: null, rules: null, file: "-" };
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === "--json") opt.json = true;
    else if (a === "--clean") opt.clean = true;
    else if (a === "--lang") opt.lang = args[++i];
    else if (a === "--source") opt.source = args[++i];
    else if (a === "--rules") opt.rules = args[++i];
    else if (a === "--ai-model") opt.aiModel = args[++i];
    else opt.file = a;
  }
  let text, source, rules;
  try {
    rules = JSON.parse(readFileSync(opt.rules ?? new URL("./rules.json", import.meta.url), "utf8"));
    text = readFileSync(opt.file === "-" ? 0 : opt.file, "utf8");
    source = opt.source ? readFileSync(opt.source, "utf8") : null;
  } catch (err) {
    process.stderr.write(`unslop_gate: ${err.message}\n`);
    process.exit(2);
  }
  let aiModel = null;
  if (opt.aiModel && opt.aiModel !== "none") {
    try {
      aiModel = JSON.parse(readFileSync(opt.aiModel, "utf8"));
    } catch (err) {
      process.stderr.write(`unslop_gate: ${err.message}\n`);
      process.exit(2);
    }
  } else if (!opt.aiModel) {
    try {
      aiModel = JSON.parse(readFileSync(new URL("./ai_model.json", import.meta.url), "utf8"));
    } catch {
      aiModel = null; // sem o arquivo, o gate segue sem a nota de IA
    }
  }
  const gate = createGate(rules, aiModel);
  if (opt.clean) {
    process.stdout.write(gate.clean(text));
    return;
  }
  const res = gate.analyze(text, { lang: opt.lang, source });
  process.stdout.write((opt.json ? JSON.stringify(res, null, 2) : render(res)) + "\n");
  process.exitCode = res.pass ? 0 : 1;
}

if (typeof process !== "undefined" && process.argv?.[1]) {
  const { pathToFileURL } = await import("node:url");
  if (import.meta.url === pathToFileURL(process.argv[1]).href) await cli();
}
