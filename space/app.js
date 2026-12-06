import { createGate } from "./gate/unslop_gate.mjs";

const MODEL = "badmuriss/unslop-detector-base";
const TRANSFORMERS = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3";
const MIN_WORDS = 40;
const CHUNK_WORDS = 300;

const T = {
  pt: {
    skip: "pular para a ferramenta",
    "nav.tool": "verificar", "nav.bench": "benchmark", "nav.use": "usar",
    "intro.h1": "seu texto tem cara de IA?",
    "intro.lede": "o unslop aponta o que denuncia a escrita de máquina, frase por frase, e dá uma nota de estilo treinada para imitar os detectores mais usados do Hugging Face. tudo roda no seu navegador: o texto que você cola fica aqui.",
    "tab.edit": "editar", "tab.read": "marcado",
    "editor.label": "texto para verificar", "editor.ph": "cole aqui um texto com 40 palavras ou mais",
    "act.run": "verificar", "act.lang": "língua do texto", "lang.auto": "detectar",
    "act.sampleAi": "exemplo com cara de IA", "act.sampleHuman": "exemplo humano",
    "empty.p1": "cole um texto e aperte verificar.",
    "empty.p2": "o gate responde na hora: checagens de estilo com o trecho citado, nota de estilo de IA e o calor de cada parágrafo. o detector neural é opcional e baixa uma vez.",
    "score.label": "nota de estilo de IA",
    "checks.caption": "checagens do gate",
    "neural.title": "detector neural",
    "neural.note": "roberta ajustado para português. baixa cerca de 125 MB uma vez e roda no seu computador.",
    "neural.run": "rodar", "neural.again": "rodar de novo",
    "heat.by": "calor dos parágrafos por", "heat.gate": "estilo", "heat.neural": "detector",
    "findings.h": "achados", fine: "nota é probabilidade de estilo, não prova de autoria.",
    "bench.h": "benchmark",
    "bench.p1": "os detectores foram treinados com DetectRL-X, posts de blog brasileiros de 2019 e textos de Claude e Codex. os números abaixo vêm de três conjuntos públicos que ficaram fora do treino, da escolha de checkpoint e dos limiares. o protocolo foi escrito antes do primeiro treino.",
    "bench.p2": "AUC: 0,5 é chute e 1,0 separa tudo. humanos marcados: parte dos textos humanos acima do limiar fixado na validação (meta de 5%).",
    "bench.pending": "a avaliação externa ainda não rodou.", "bench.protocol": "ler o protocolo", "bench.code": "código do benchmark",
    "use.h": "usar", "use.agent.h": "no seu agente",
    "use.agent.p": "skill para Claude Code, Codex e outros agentes. escreve, revisa e audita texto com o mesmo gate desta página.",
    "use.cli.h": "na linha de comando", "use.cli.p": "o gate só precisa de python 3. o detector pede onnxruntime e tokenizers.",
    "use.code.h": "no seu código", "use.code.p": "o detector é um modelo comum do Hub, com pesos abertos.",
    "links.base": "125M, roda em CPU", "links.large": "435M, mais preciso", "links.repo": "skill, gate e benchmark",
    words: (n) => `${n} ${n === 1 ? "palavra" : "palavras"}`,
    band: { alta: "alta", "média": "média", baixa: "baixa", curto: "curto" },
    why: (xs) => `mais pesam: ${xs.join(", ")}`,
    short: (n) => `texto curto demais (${n} palavras). a nota pede ${MIN_WORDS} ou mais.`,
    ptOnly: "a nota de estilo é só para português. o detector neural cobre inglês também.",
    noModel: "nota de estilo indisponível nesta versão.",
    pass: "o gate passa: nenhuma checagem automática falhou.",
    fail: (cs) => `o gate falha em ${cs.join(", ")}.`,
    st: { pass: "passa", fail: "falha", manual: "manual", "n/a": "n/a" },
    restPass: "passam", restManual: "pedem leitura", restNa: "não se aplicam",
    noFindings: "nenhum achado. sem marca mecânica não quer dizer texto humano.",
    line: "linha",
    sev: { critica: "crítica", alta: "alta", media: "média", baixa: "baixa" },
    loading: (p) => `baixando o modelo: ${p}%`, scoring: "medindo...",
    neuralOut: (s) => `P(IA) do texto inteiro`,
    neuralErr: "não consegui carregar o detector. confira a conexão e tente de novo.",
    nothing: "cole um texto primeiro.",
    sets: { iberaut_pt_test: "IberAuTexTification PT", samambas_pt_test: "Samambas PT", coling_en_test: "COLING 2025 EN", detectrlx_general_test: "DetectRL-X PT" },
    setSub: { iberaut_pt_test: "externo", samambas_pt_test: "externo", coling_en_test: "externo", detectrlx_general_test: "mesma fonte do treino" },
    groups: { ours: "treinados aqui", teachers: "professores, sem alteração", held: "sem papel no treino" },
    model: "modelo", humans: (x) => `${x}% humanos`,
    checks: {
      U1: "artefato de chat", U2: "fato novo", U3: "fonte de números e citações", U4: "tríade obrigatória",
      U5: "formatação limpa", U6: "ritmo variado", U7: "paralelismo negativo", U8: "uma entidade, um nome",
      P1: "travessão", P2: "gerúndio de call center", P3: "abertura sem cerimônia", P4: "fecho concreto",
      P5: "vocabulário-muleta", P6: "Unicode invisível", P7: "revelação com dois-pontos", P8: "gerúndio de arremate",
    },
  },
  en: {
    skip: "skip to the tool",
    "nav.tool": "check", "nav.bench": "benchmark", "nav.use": "use",
    "intro.h1": "does your text read as AI?",
    "intro.lede": "unslop points at what gives machine writing away, sentence by sentence, and gives a style score trained to mimic the most used detectors on Hugging Face. everything runs in your browser: what you paste stays here.",
    "tab.edit": "edit", "tab.read": "marked",
    "editor.label": "text to check", "editor.ph": "paste a text with 40 words or more",
    "act.run": "check", "act.lang": "text language", "lang.auto": "detect",
    "act.sampleAi": "AI-sounding sample", "act.sampleHuman": "human sample",
    "empty.p1": "paste a text and press check.",
    "empty.p2": "the gate answers at once: style checks with the quoted passage, an AI-style score and the heat of each paragraph. the neural detector is optional and downloads once.",
    "score.label": "AI-style score",
    "checks.caption": "gate checks",
    "neural.title": "neural detector",
    "neural.note": "RoBERTa fine-tuned for Portuguese. downloads about 125 MB once and runs on your computer.",
    "neural.run": "run", "neural.again": "run again",
    "heat.by": "paragraph heat by", "heat.gate": "style", "heat.neural": "detector",
    "findings.h": "findings", fine: "a score is a probability of style, not proof of authorship.",
    "bench.h": "benchmark",
    "bench.p1": "the detectors trained on DetectRL-X, Brazilian blog posts from 2019 and texts by Claude and Codex. the numbers below come from three public sets that stayed out of training, checkpoint choice and thresholds. the protocol was written before the first training run.",
    "bench.p2": "AUC: 0.5 is a coin flip and 1.0 separates everything. humans flagged: share of human texts above the threshold fixed on validation (target 5%).",
    "bench.pending": "the external evaluation has not run yet.", "bench.protocol": "read the protocol", "bench.code": "benchmark code",
    "use.h": "use", "use.agent.h": "in your agent",
    "use.agent.p": "a skill for Claude Code, Codex and other agents. it writes, edits and audits text with the same gate as this page.",
    "use.cli.h": "on the command line", "use.cli.p": "the gate needs only python 3. the detector needs onnxruntime and tokenizers.",
    "use.code.h": "in your code", "use.code.p": "the detector is a regular Hub model with open weights.",
    "links.base": "125M, runs on CPU", "links.large": "435M, more accurate", "links.repo": "skill, gate and benchmark",
    words: (n) => `${n} ${n === 1 ? "word" : "words"}`,
    band: { alta: "high", "média": "medium", baixa: "low", curto: "short" },
    why: (xs) => `driven by: ${xs.join(", ")}`,
    short: (n) => `text too short (${n} words). the score needs ${MIN_WORDS} or more.`,
    ptOnly: "the style score covers Portuguese only. the neural detector also covers English.",
    noModel: "style score unavailable in this version.",
    pass: "the gate passes: no automatic check failed.",
    fail: (cs) => `the gate fails on ${cs.join(", ")}.`,
    st: { pass: "pass", fail: "fail", manual: "manual", "n/a": "n/a" },
    restPass: "pass", restManual: "need a reader", restNa: "do not apply",
    noFindings: "no findings. no mechanical tell does not mean human text.",
    line: "line",
    sev: { critica: "critical", alta: "high", media: "medium", baixa: "low" },
    loading: (p) => `downloading the model: ${p}%`, scoring: "scoring...",
    neuralOut: () => "P(AI) for the whole text",
    neuralErr: "could not load the detector. check the connection and try again.",
    nothing: "paste a text first.",
    sets: { iberaut_pt_test: "IberAuTexTification PT", samambas_pt_test: "Samambas PT", coling_en_test: "COLING 2025 EN", detectrlx_general_test: "DetectRL-X PT" },
    setSub: { iberaut_pt_test: "external", samambas_pt_test: "external", coling_en_test: "external", detectrlx_general_test: "same source as training" },
    groups: { ours: "trained here", teachers: "teachers, unchanged", held: "no role in training" },
    model: "model", humans: (x) => `${x}% humans`,
    checks: {
      U1: "chat artifacts", U2: "new facts", U3: "sources for numbers and quotes", U4: "forced triads",
      U5: "clean formatting", U6: "varied rhythm", U7: "negative parallelism", U8: "one entity, one name",
      P1: "em dash", P2: "call-center gerund", P3: "no ceremonial opening", P4: "concrete closing",
      P5: "crutch words", P6: "invisible Unicode", P7: "reveal colon", P8: "trailing gerund",
    },
  },
};

const MODELS = [
  ["ours", "unslop-ft-large", "unslop-detector-large"],
  ["ours", "unslop-ft-base", "unslop-detector-base"],
  ["ours", "gate-linear", { pt: "gate, nota de estilo", en: "gate, style score" }],
  ["ours", "gate-checks", { pt: "gate, checagens que falham", en: "gate, failed checks" }],
  ["teachers", "tropa-mini", "tropa-mini"],
  ["teachers", "desklib-v1.01", "desklib v1.01"],
  ["teachers", "fakespot-roberta", "Fakespot RoBERTa"],
  ["held", "vanguard-modernbert", "vanguard ModernBERT"],
  ["held", "tabularis-modernbert", "tabularis ModernBERT"],
  ["held", "binoculars-qwen2.5-1.5b", "Binoculars, Qwen2.5-1.5B"],
];
const SETS = ["iberaut_pt_test", "samambas_pt_test", "coling_en_test", "detectrlx_general_test"];

const $ = (s) => document.querySelector(s);
const el = {
  editor: $("#editor"), reader: $("#reader"), count: $("#count"), run: $("#run"), lang: $("#lang"),
  tabEdit: $("#tab-edit"), tabRead: $("#tab-read"), empty: $("#empty"), result: $("#result"),
  scoreVal: $("#score-val"), band: $("#score-band"), needle: $("#needle"), mid: $("#scale-mid"), hi: $("#scale-hi"),
  why: $("#score-why"), verdict: $("#verdict"), checks: $("#checks tbody"), findings: $("#findings"),
  nRun: $("#neural-run"), nProg: $("#neural-progress"), nOut: $("#neural-out"), heat: $("#heat-switch"),
  bench: $("#bench-table"),
};

let ui = new URLSearchParams(location.search).get("ui") || localStorage.getItem("unslop-ui") || "pt";
let gate = null;
let aiModel = null;
let samples = null;
let results = null;
let last = null; // { text, res }
let neural = null; // { doc, paragraphs: [{start, end, score}] }
let heatBy = "gate";
let classifier = null;

const t = (k) => T[ui][k] ?? T.pt[k] ?? k;
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const wordsOf = (s) => (s.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu) ?? []).length;
const fmt = (x) => x.toFixed(2);

function applyLang() {
  document.documentElement.lang = ui === "pt" ? "pt-BR" : "en";
  document.querySelectorAll("[data-i18n]").forEach((n) => {
    const v = T[ui][n.dataset.i18n];
    if (typeof v === "string") n.textContent = v;
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((n) => { n.placeholder = t(n.dataset.i18nPlaceholder); });
  document.querySelectorAll(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === ui)));
  updateCount();
  if (last) render();
  renderBench();
}

function updateCount() {
  el.count.textContent = T[ui].words(wordsOf(el.editor.value));
}

function setTab(read) {
  el.tabEdit.setAttribute("aria-selected", String(!read));
  el.tabRead.setAttribute("aria-selected", String(read));
  el.editor.hidden = read;
  el.reader.hidden = !read;
}

async function boot() {
  const [rules, model, smp, res] = await Promise.all([
    fetch("gate/rules.json").then((r) => r.json()),
    fetch("gate/ai_model.json").then((r) => (r.ok ? r.json() : null)).catch(() => null),
    fetch("data/samples.json").then((r) => r.json()).catch(() => null),
    fetch("data/results.json").then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ]);
  aiModel = model;
  gate = createGate(rules, model);
  samples = smp;
  results = res;
  applyLang();
  const sample = new URLSearchParams(location.search).get("sample");
  if (sample && samples?.[sample]) {
    el.editor.value = samples[sample];
    updateCount();
    check();
    if (new URLSearchParams(location.search).get("neural") === "1") runNeural();
  }
}

function check() {
  const text = el.editor.value;
  if (!text.trim()) {
    el.editor.focus();
    el.count.textContent = t("nothing");
    return;
  }
  const res = gate.analyze(text, { lang: el.lang.value });
  last = { text, res };
  neural = null;
  heatBy = "gate";
  el.nOut.hidden = true;
  el.heat.hidden = true;
  el.nRun.textContent = t("neural.run");
  render(true);
  el.tabRead.disabled = false;
  setTab(true);
}

function render(animate = false) {
  const { res } = last;
  el.empty.hidden = true;
  el.result.hidden = false;
  const ai = res.ai;
  // nota
  if (ai && ai.score !== null) {
    const cut = aiModel.bands;
    el.mid.style.left = `${cut.media * 100}%`;
    el.hi.style.left = `${cut.alta * 100}%`;
    el.needle.hidden = false;
    countUp(ai.score, animate);
    el.needle.style.left = `${ai.score * 100}%`;
    const key = ai.band === "média" ? "media" : ai.band;
    el.band.className = `band b-${key}`;
    el.band.textContent = T[ui].band[ai.band];
    el.band.hidden = false;
    el.why.textContent = ai.top.length ? T[ui].why(ai.top.slice(0, 4).map((x) => x.feature)) : "";
  } else {
    el.scoreVal.textContent = "--";
    el.band.hidden = true;
    el.needle.hidden = true;
    el.why.textContent = !aiModel ? t("noModel") : ai ? T[ui].short(ai.words) : t("ptOnly");
  }
  // veredito
  el.verdict.innerHTML = res.pass
    ? `<span class="pass">${esc(t("pass"))}</span>`
    : `<span class="fail">${esc(T[ui].fail(res.failed_checks))}</span>`;
  // checagens
  // checagens: só as que falham, com nome; as outras numa linha
  const entries = Object.entries(res.checks);
  const fails = entries.filter(([, v]) => v.status === "fail");
  const codes = (st) => entries.filter(([, v]) => v.status === st).map(([c]) => c).join(" · ");
  const rest = [["pass", T[ui].restPass], ["manual", T[ui].restManual], ["n/a", T[ui].restNa]]
    .map(([st, label]) => (codes(st) ? `<span><span class="st-${st === "n/a" ? "na" : st}">${esc(label)}</span> ${codes(st)}</span>` : ""))
    .filter(Boolean).join("");
  el.checks.innerHTML = fails.map(([c, v]) =>
    `<tr><td class="code">${c}</td><td class="name">${esc(T[ui].checks[c] ?? c)}</td><td class="st st-fail">${v.count || ""}</td></tr>`).join("")
    + `<tr class="rest"><td colspan="3">${rest}</td></tr>`;
  // achados agrupados por regra, na ordem em que aparecem
  const groups = new Map();
  const rank = { critica: 0, alta: 1, media: 2, baixa: 3 };
  res.findings.forEach((f, i) => {
    const g = groups.get(f.rule) ?? { ...f, items: [] };
    if (rank[f.severity] < rank[g.severity]) g.severity = f.severity;
    g.items.push({ i, line: f.line, excerpt: f.excerpt });
    groups.set(f.rule, g);
  });
  el.findings.innerHTML = groups.size
    ? [...groups.values()].map((g) => `<li>
        <div class="f-top"><span class="f-sev sev-${g.severity}">${esc(T[ui].sev[g.severity])}</span><span>${g.check ?? ""}</span><span>${esc(g.rule)}</span>${g.items.length > 1 ? `<span>× ${g.items.length}</span>` : ""}</div>
        <p class="f-msg">${esc(g.message)}</p>
        <div class="f-items">${g.items.map((x) => `<button type="button" data-i="${x.i}"><span class="ln">L${x.line}</span>${esc(x.excerpt)}</button>`).join("")}</div>
        ${g.fix ? `<p class="f-fix">${esc(g.fix)}</p>` : ""}</li>`).join("")
    : `<li class="muted">${esc(t("noFindings"))}</li>`;
  renderReader();
}

function countUp(target, animate) {
  if (!animate || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.scoreVal.textContent = fmt(target);
    return;
  }
  const t0 = performance.now();
  const dur = 700;
  const step = (now) => {
    const k = Math.min(1, (now - t0) / dur);
    const e = 1 - Math.pow(2, -10 * k);
    el.scoreVal.textContent = fmt(target * (k === 1 ? 1 : e));
    if (k < 1) requestAnimationFrame(step);
  };
  el.needle.style.transition = "none";
  el.needle.style.left = "0%";
  void el.needle.offsetWidth;
  el.needle.style.transition = "";
  requestAnimationFrame(step);
}

function heatRanges() {
  if (heatBy === "neural" && neural) return neural.paragraphs;
  return last.res.ai?.paragraphs ?? [];
}

function renderReader() {
  const { text, res } = last;
  const cps = Array.from(text);
  const ranges = heatRanges().slice().sort((a, b) => a.start - b.start);
  const kept = [];
  let end = -1;
  res.findings.map((f, i) => ({ ...f, i })).sort((a, b) => a.start - b.start || b.end - a.end).forEach((f) => {
    if (f.end > f.start && f.start >= end) { kept.push(f); end = f.end; }
  });
  const cuts = new Set([0, cps.length]);
  ranges.forEach((r) => { cuts.add(r.start); cuts.add(r.end); });
  kept.forEach((f) => { cuts.add(f.start); cuts.add(f.end); });
  const pts = [...cuts].filter((x) => x >= 0 && x <= cps.length).sort((a, b) => a - b);
  let html = "";
  let ri = 0;
  let fi = 0;
  for (let k = 0; k < pts.length - 1; k++) {
    const a = pts[k];
    const b = pts[k + 1];
    while (ri < ranges.length && ranges[ri].end <= a) ri++;
    while (fi < kept.length && kept[fi].end <= a) fi++;
    const r = ri < ranges.length && ranges[ri].start <= a ? ranges[ri] : null;
    const f = fi < kept.length && kept[fi].start <= a ? kept[fi] : null;
    let seg = esc(cps.slice(a, b).join(""));
    if (f) seg = `<mark class="sev-${f.severity}" data-i="${f.i}" title="${esc(`${f.check ?? ""} ${f.rule}: ${f.message}`)}">${seg}</mark>`;
    if (r) {
      const tag = r.start === a ? `<span class="tag">${fmt(r.score)}</span>` : "";
      seg = `<span class="para" style="--h:${r.score.toFixed(3)}">${tag}${seg}</span>`;
    }
    html += seg;
  }
  el.reader.innerHTML = html;
}

function focusFinding(i) {
  document.querySelectorAll(".on").forEach((n) => n.classList.remove("on"));
  setTab(true);
  const marks = el.reader.querySelectorAll(`mark[data-i="${i}"]`);
  marks.forEach((m) => m.classList.add("on"));
  el.findings.querySelector(`button[data-i="${i}"]`)?.classList.add("on");
  marks[0]?.scrollIntoView({ block: "center", behavior: "smooth" });
}

// detector neural ------------------------------------------------------------
function proseParagraphs(text) {
  const cps = Array.from(text);
  const out = [];
  let start = 0;
  const flush = (s, e) => {
    const body = cps.slice(s, e).join("");
    const trimmed = body.trim();
    if (!trimmed || /^(#|```|\||>|[-*+] |\d+[.)] )/.test(trimmed)) return;
    if (wordsOf(trimmed) < MIN_WORDS) return;
    const lead = body.length - body.trimStart().length;
    out.push({ start: s + Array.from(body.slice(0, lead)).length, end: e, text: trimmed });
  };
  for (let i = 0; i <= cps.length; i++) {
    const blank = i === cps.length || (cps[i] === "\n" && /^\s*\n/.test(cps.slice(i + 1, i + 200).join("")));
    if (blank) {
      flush(start, i);
      while (i < cps.length && /\s/.test(cps[i])) i++;
      start = i;
    }
  }
  return out;
}

function chunks(text) {
  const sents = text.replace(/\s+/g, " ").trim().split(/(?<=[.!?…])\s+/);
  const out = [];
  let cur = [];
  let n = 0;
  for (const s of sents) {
    const w = s.split(" ").length;
    if (cur.length && n + w > CHUNK_WORDS) { out.push(cur.join(" ")); cur = []; n = 0; }
    cur.push(s);
    n += w;
  }
  if (cur.length) out.push(cur.join(" "));
  return out.filter((c) => c.trim());
}

function aiProb(out) {
  const arr = Array.isArray(out) ? out : [out];
  const hit = arr.find((x) => /^(ai|machine|generated|label_1)$/i.test(x.label));
  return hit ? hit.score : 1 - (arr.find((x) => /^(human|label_0)$/i.test(x.label))?.score ?? 0.5);
}

async function runNeural() {
  if (!last) { check(); if (!last) return; }
  el.nRun.disabled = true;
  el.nProg.hidden = false;
  el.nOut.hidden = false;
  el.nOut.classList.remove("err");
  const bar = el.nProg.querySelector(".bar");
  try {
    if (!classifier) {
      el.nOut.textContent = T[ui].loading(0);
      const { pipeline, env } = await import(TRANSFORMERS);
      let id = MODEL;
      if (new URLSearchParams(location.search).get("model") === "local") {
        env.allowRemoteModels = false;
        env.allowLocalModels = true;
        env.localModelPath = new URL("models/", location.href).href;
        id = "unslop-detector-base";
      }
      classifier = await pipeline("text-classification", id, {
        dtype: "q8",
        progress_callback: (p) => {
          if (p.status === "progress" && /\.onnx$/.test(p.file ?? "")) {
            const pct = Math.round(p.progress ?? 0);
            bar.style.width = `${pct}%`;
            el.nOut.textContent = T[ui].loading(pct);
          }
        },
      });
    }
    bar.style.width = "100%";
    el.nOut.textContent = t("scoring");
    const { text } = last;
    const cs = chunks(text);
    const pars = proseParagraphs(text);
    const all = [...cs, ...pars.map((p) => p.text)];
    const outs = await classifier(all, { top_k: null, truncation: true });
    const probs = outs.map(aiProb);
    const w = cs.map((c) => c.split(" ").length);
    const doc = probs.slice(0, cs.length).reduce((acc, p, i) => acc + p * w[i], 0) / Math.max(1, w.reduce((a, b) => a + b, 0));
    neural = { doc, paragraphs: pars.map((p, i) => ({ start: p.start, end: p.end, score: probs[cs.length + i] })) };
    el.nOut.innerHTML = `<strong>${fmt(doc)}</strong><span class="muted small">${esc(T[ui].neuralOut(doc))}</span>`;
    el.nProg.hidden = true;
    el.nRun.textContent = t("neural.again");
    if (neural.paragraphs.length) {
      el.heat.hidden = false;
      setHeat("neural");
    }
  } catch (err) {
    console.error(err);
    el.nOut.textContent = t("neuralErr");
    el.nOut.classList.add("err");
    el.nProg.hidden = true;
  } finally {
    el.nRun.disabled = false;
  }
}

function setHeat(by) {
  heatBy = by;
  el.heat.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.heat === by)));
  renderReader();
}

// benchmark ------------------------------------------------------------------
function renderBench() {
  if (!results) return;
  const ext = { ...results.external, ...results.in_distribution };
  const sets = SETS.filter((s) => ext[s]);
  const best = {};
  sets.forEach((s) => { best[s] = Math.max(...Object.values(ext[s]).map((x) => x.auc ?? 0)); });
  let html = `<table class="bt"><thead><tr><th>${esc(t("model"))}</th>${sets.map((s) =>
    `<th>${esc(T[ui].sets[s])}<span class="sub">${esc(T[ui].setSub[s])}</span></th>`).join("")}</tr></thead><tbody>`;
  let grp = null;
  for (const [g, key, label] of MODELS) {
    if (!sets.some((s) => ext[s][key])) continue;
    if (g !== grp) { grp = g; html += `<tr class="grp"><td colspan="${sets.length + 1}">${esc(T[ui].groups[g])}</td></tr>`; }
    const name = typeof label === "string" ? label : label[ui];
    html += `<tr class="${g === "ours" ? "ours" : ""}"><td>${esc(name)}</td>${sets.map((s) => {
      const x = ext[s][key];
      if (!x) return "<td class=\"muted\">·</td>";
      const flag = x.humans_flagged_at_val_thr;
      const sub = flag === undefined ? "" : `<span class="sub">${T[ui].humans(Math.round(flag * 100))}</span>`;
      return `<td class="${x.auc === best[s] ? "best" : ""}">${x.auc.toFixed(3)}${sub}</td>`;
    }).join("")}</tr>`;
  }
  el.bench.innerHTML = html + "</tbody></table>";
}

// eventos --------------------------------------------------------------------
el.editor.addEventListener("input", updateCount);
el.editor.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") check(); });
el.run.addEventListener("click", check);
el.tabEdit.addEventListener("click", () => setTab(false));
el.tabRead.addEventListener("click", () => setTab(true));
el.nRun.addEventListener("click", runNeural);
el.heat.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) setHeat(b.dataset.heat); });
el.findings.addEventListener("click", (e) => { const b = e.target.closest("button[data-i]"); if (b) focusFinding(b.dataset.i); });
document.querySelectorAll("[data-sample]").forEach((b) => b.addEventListener("click", () => {
  if (!samples) return;
  el.editor.value = samples[b.dataset.sample];
  setTab(false);
  updateCount();
  check();
}));
document.querySelectorAll(".lang button").forEach((b) => b.addEventListener("click", () => {
  ui = b.dataset.lang;
  localStorage.setItem("unslop-ui", ui);
  applyLang();
}));
document.querySelectorAll(".copy").forEach((b) => b.addEventListener("click", async () => {
  const code = b.parentElement.querySelector("code").textContent;
  try {
    await navigator.clipboard.writeText(code);
    b.classList.add("done");
    setTimeout(() => b.classList.remove("done"), 1200);
  } catch { /* sem permissão de área de transferência */ }
}));

boot();
