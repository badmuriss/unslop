<p align="center"><img src="docs/banner.png" width="720" alt="unslop wordmark on a dark ink background, the letters slop struck through in amber, with the tagline: a writing system that removes the AI accent"></p>

<p align="center"><b>A writing system that drafts, edits, audits and scores prose, with a deterministic gate for the mechanical tells.</b></p>

<p align="center">
  <a href="#license"><img src="https://img.shields.io/badge/license-CC--BY--SA--4.0-blue?style=flat-square" alt="CC BY-SA 4.0 license"></a>
  <a href="https://skills.sh"><img src="https://img.shields.io/badge/agent-skill-black?style=flat-square" alt="agent skill"></a>
  <img src="https://img.shields.io/badge/version-3.0.0-green?style=flat-square" alt="version 3.0.0">
  <a href="https://github.com/badmuriss/unslop/stargazers"><img src="https://img.shields.io/github/stars/badmuriss/unslop?style=flat-square" alt="GitHub stars"></a>
  <a href="https://github.com/badmuriss/unslop/commits/main"><img src="https://img.shields.io/github/last-commit/badmuriss/unslop?style=flat-square" alt="last commit"></a>
</p>

<p align="center">
  <a href="#the-five-modes">The five modes</a> ·
  <a href="#the-gate">The gate</a> ·
  <a href="#benchmarks">Benchmarks</a> ·
  <a href="#the-brazilian-portuguese-layer">The pt-br layer</a> ·
  <a href="#install">Install</a> ·
  <a href="#credit">Credit</a>
</p>

## Install

Cross-agent [skills](https://skills.sh) format. Works with Claude Code, Codex, OpenCode, Cursor, and any agent that can follow an instruction file:

```bash
npx skills add badmuriss/unslop
```

Or plain git:

```bash
git clone https://github.com/badmuriss/unslop ~/.agents/skills/unslop
```

Then ask for a mode: "write a launch post about X", "unslop this", "is this text AI?", "score this", or "remove the AI watermark from this file". Any capable LLM can also run it as a plain instruction set.

Clarify only material missing information. Use the current host's question tool
when available, or ask directly in chat; no particular tool name or harness is required.

Works at three layers: the words on the page, the choices underneath them, and Brazilian Portuguese, which the English tell lists get wrong.

Most humanizers stop at the surface. They kill an em dash, swap `delve` for `explore`, and call it done. That barely helps. When Russell and coauthors trained a classifier to spot AI fiction from narrative structure alone, with every stylistic cue stripped out, it still hit 93.2% macro-F1. Then they ran a state of the art surface rewriter over the AI text and detection dropped by 1.6 points. Almost nothing. The tell was never in the vocabulary. It was in what the story chose to do.

v1 cleaned both layers. v2 turned that into a system that also writes, audits and grades. v3 moves every check that can be mechanical out of the model's judgment and into code: a gate that gives the same answer every time, in Python and in the browser. It also ships an AI-text detector for Portuguese, trained here and tested on sets it never saw, and a [Space](https://huggingface.co/spaces/badmuriss/unslop) where all of it runs in the browser.

## The five modes

The entry point selects the smallest pipeline for the request.

| Mode | You say | It does |
|------|---------|---------|
| **write** | "write a post about X" | brief, voice calibration, draft, unslop pass, rubric, eval, delivery |
| **edit** | "unslop this", "humanize this" | the v1 flow, plus the eval at the end |
| **detect** | "is this AI?" | audit only, nothing rewritten |
| **score** | "grade this" | rubric with a number and a reason per dimension |
| **clean** | "remove watermark", "clean AI metadata" | rewrite prose or route deterministic cleanup to `remove-ai-marks` |

The clean mode distinguishes prose rewriting from technical removal. Text style stays here; invisible Unicode, images, C2PA, EXIF/XMP, PDFs and other containers go to the dedicated `remove-ai-marks` skill. Neither path claims to prove human authorship.

**Detect names the pattern.** The failure mode of every AI detector, human or machine, is the confident vibe check. This mode is not allowed to say `this feels like AI`. Every finding is a row: line number, named pattern, the exact excerpt, severity. Nothing found means nothing found, and it says so instead of inventing a case.

**A rubric with a cut line.** Five dimensions, direction, rhythm, confidence, authenticity, density, each 1 to 10, each with concrete band descriptors so a 3 and an 8 are not a matter of mood. Below 35 out of 50, rewrite. Any single dimension at 3 or below, rewrite that dimension even if the total passes.

**A separate eval the skill runs on itself.** `eval.md` holds 20 binary checks: zero em dashes in pt-br text, zero `estarei enviando`, no number without a source, no set of lists where every list has exactly three items, no sentence containing a fact that was not in the original. The gate decides fourteen of them on its own and a fifteenth, U2, when it also gets the source text. The rest need a reader. The skill runs the eval against its own output before delivering, fixes what failed, and reports the result.

**Factual integrity as a hard rule.** A rewrite may not add a fact, name, number, date or quote that was not in the source. Style operation, never a research operation. Quotes from real people are frozen, even when they contain patterns on the list.

**Voice calibration.** Paste 2 or 3 paragraphs you actually wrote, or point at a voice profile file. The skill extracts sentence length, person, formality, punctuation habits and rhythm, then mirrors those instead of its own defaults.

**Load on demand.** SKILL.md orchestrates and holds the two original layers. The long lists live in `references/` and are read only when the mode needs them.

## The gate

`scripts/unslop_gate.py` is a deterministic checker with no dependencies beyond the Python standard library. `scripts/unslop_gate.mjs` is the same checker for Node and the browser. Both read one rules file, `scripts/rules.json`, and a parity test in `tests/` fails if they ever disagree on a finding, an offset or a verdict.

```bash
python3 scripts/unslop_gate.py post.md                       # human-readable report, exit 1 on failure
python3 scripts/unslop_gate.py post.md --json                # findings with offsets, for tooling
python3 scripts/unslop_gate.py edit.md --source original.md  # also flags names and numbers absent from the source
python3 scripts/unslop_gate.py post.md --clean > clean.md    # strips invisible Unicode, fixes homoglyphs
node scripts/unslop_gate.mjs post.md --json                  # same result from the JS version
```

It decides U1, U3 to U7 and P1 to P8 of `eval.md` on its own, and U2 when it gets the source. The two checks that need a reader, one-entity-one-name and the judgment half of sourcing, come back as `manual`. On top of the eval it reports stylometry: sentence-length burstiness (coefficient of variation), dash count, crutch density per 300 words, type-token ratio. It also finds zero width characters, bidi controls, Unicode tags, narrow no-break spaces and Cyrillic or Greek letters hiding inside Latin words.

Code blocks, inline code, URLs and block quotes are skipped, because quoting someone else is allowed to contain the patterns. Fiction dialogue is allowed too: a line that opens with a dash, and a dash followed by a speech verb (`— disse ela`). So are numeric ranges like `2024–2026`.

A passing gate means the mechanical tells are absent. It does not mean a human wrote the text, and the skill never claims it does.

For Portuguese text of 40 words or more, the report also carries an AI-style score from 0 to 1, per text and per paragraph, with the features that weigh most and a band (`baixa`, `média`, `alta`). It is a linear model, `scripts/ai_model.json`, trained to agree with three popular detectors on the Hub, and both implementations compute it with no extra dependency. The skill uses it to decide which paragraphs to revise first. It is never proof of authorship.

For a second opinion, `scripts/unslop_detect.py` runs [unslop-detector-base](https://huggingface.co/badmuriss/unslop-detector-base), the detector trained here, on CPU (about 125 MB, downloaded once):

```bash
pip install onnxruntime tokenizers huggingface_hub
python3 scripts/unslop_detect.py post.md                        # P(AI) for the text and each paragraph
python3 scripts/unslop_detect.py post.md --models unslop,unslop-large
```

```python
import sys; sys.path.insert(0, "scripts")
from unslop_gate import analyze
report = analyze(open("post.md").read())
report["pass"], report["failed_checks"], report["stats"]["burstiness_cv"]
```

Tests: `python3 -m unittest discover -s tests` (the parity half needs Node 20 or newer).

## Benchmarks

Three questions, measured on Brazilian Portuguese with public data built for AI text detection. Method, data licenses and the scripts that reproduce every number are in [`bench/README.md`](bench/README.md).

### Does the gate see what detectors see?

The gate ran on the Portuguese test split of [DetectRL-X](https://huggingface.co/datasets/WUJUNCHAO/DetectRL-X) (ACL 2026), where 3,000 human texts sit next to 3,000 texts on the same topics from DeepSeek-V3, Gemini 2.5 Flash, GPT-4o and Qwen-Max. It also ran on the Portuguese test set of [IberAuTexTification](https://huggingface.co/datasets/Genaios/iberautextification) (IberLEF 2024). Five detectors from the Hugging Face Hub, Binoculars and a Portuguese BERT judge trained here on the DetectRL-X train split scored the same texts.

<!-- bench:b1 -->
| Detector | DetectRL-X PT, AUC | IberAuTexTification PT, AUC | Human texts flagged (DetectRL-X) |
| --- | --- | --- | --- |
| **unslop gate**, failed checks | **0.868** | 0.538 | 40% fail the gate |
| **unslop gate**, marks per 100 words | 0.807 | 0.574 | |
| sentence-length burstiness alone | 0.808 | 0.512 | |
| desklib v1.01 | 0.866 | 0.785 | 6% |
| Fakespot RoBERTa | 0.920 | 0.704 | 8% |
| Hello-SimpleAI RoBERTa | 0.559 | 0.581 | 0% |
| AICodexLab ModernBERT | 0.640 | 0.585 | 0% |
| Oxidane TMR | 0.492 | 0.601 | 4% |
| Binoculars (Qwen2.5-1.5B) | 0.710 | 0.738 | n/a (score, no threshold) |
| BERTimbau judge (trained here) | 1.000 | 0.677 | 1% |

| DetectRL-X PT variant | Gate AUC (failed checks) | Pairwise accuracy | AI texts that fail | Human texts that fail |
| --- | --- | --- | --- | --- |
| general | 0.868 | 83% | 92% | 40% |
| polishing | 0.851 | 81% | 92% | 41% |
| zero-width insertion | 0.949 | 100% | 100% | 41% |

| Rule | Check | In human texts | In AI texts |
| --- | --- | --- | --- |
| `crutch` | P5 | 30% | 81% |
| `gerund_tail` | P8 | 3% | 47% |
| `neg_parallel` | U7 | 3% | 37% |
| `low_burstiness` | U6 | 3% | 31% |
| `travessao` | P1 | 25% | 37% |
| `inflated` | score only | 1% | 12% |
| `copula_avoidance` | score only | 1% | 6% |
| `vague_attribution` | U3 | 0% | 2% |
| `invisible_unicode` (fires more on humans) | P6 | 6% | 0% |
| `redundant_explainer` (fires more on humans) | score only | 7% | 2% |
| `short_run` (fires more on humans) | U6 | 7% | 3% |

In human texts, `invisible_unicode` is nearly always a no-break space or a soft hyphen copied from the web. Those come back as low-severity warnings and do not fail P6.
<!-- /bench:b1 -->

What the tables say:

- Counting failed checks, with no model at all, separates human from AI on DetectRL-X about as well as desklib, a DeBERTa-large detector. Fakespot does better. The other three Hub detectors stay between 0.49 and 0.64 in Portuguese.
- The zero-width attack is caught in every AI text, since invisible characters fail P6 on sight.
- On IberAuTexTification the gate is close to chance, while desklib and Binoculars hold up (0.78 and 0.74). Those texts are short (median 69 words) and come from 2023 models that had not picked up today's habits yet. The gate looks for those habits, and a 40-word answer rarely has room for them.
- The gate fails 40% of the human texts. The travessão is the biggest reason: it is the only failed check in 16% of them. That is the price of a house rule, paid on purpose, because a style gate answers "would I publish this?" while a detector answers "who wrote this?".
- The BERT judge scores 0.9998 on DetectRL-X and 0.68 on IberAuTexTification. It learned that dataset, and the second number is the one to believe.

The rhythm thresholds of U6 and the severity of soft hyphens were set on the DetectRL-X train split. Every number above comes from test.

### Does the skill make AI text read as human?

98 Portuguese AI texts went through four rewrites each. 38 came from the DetectRL-X test split; the other 60 are fresh drafts that Claude and Codex wrote from short topic notes taken from human texts. Claude Code (Sonnet) and Codex CLI (gpt-6.2-sol, low reasoning effort) each rewrote every text twice: once with a plain prompt ("rewrite this so it sounds more human and natural, the way a Brazilian would write it, keep the facts") and once following this skill in edit mode. That makes 392 runs, with no user memory, plugins or MCP servers in either agent. Detectors that scored below 0.65 AUC in the first benchmark are left out of these tables.

<!-- bench:b2 -->
| Text | desklib v1.01, P(AI) | Fakespot RoBERTa, P(AI) | Binoculars (Qwen2.5-1.5B), ratio (lower reads as AI) | BERTimbau judge (trained here), P(AI) |
| --- | --- | --- | --- | --- |
| Human original | 0.11 (2% flagged) | 0.11 (7% flagged) | 1.000 | 0.00 (0% flagged) |
| AI original | 0.44 (38% flagged) | 0.43 (37% flagged) | 0.967 | 0.66 (65% flagged) |
| Claude, naive prompt | 0.27 (21% flagged) | 0.21 (11% flagged) | 0.961 | 0.36 (37% flagged) |
| **Claude + unslop** | 0.33 (29% flagged) | 0.24 (14% flagged) | 0.974 | 0.42 (43% flagged) |
| Codex, naive prompt | 0.41 (41% flagged) | 0.21 (13% flagged) | 0.951 | 0.34 (35% flagged) |
| **Codex + unslop** | 0.33 (29% flagged) | 0.27 (18% flagged) | 0.961 | 0.06 (6% flagged) |

| Text | Passes the gate | Failed checks | Texts with a new name or number | Input numbers lost | Length vs input | Ran the gate | Seconds per run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Human original | 63% | 0.43 |  |  |  |  |  |
| AI original | 51% | 0.83 |  |  |  |  |  |
| Claude, naive prompt | 58% | 0.45 | 4% | 2% | 1.02 |  | 10 |
| **Claude + unslop** | 98% | 0.03 | 0% | 2% | 0.92 | 100% | 18 |
| Codex, naive prompt | 71% | 0.30 | 2% | 3% | 0.96 |  | 23 |
| **Codex + unslop** | 97% | 0.03 | 0% | 4% | 0.87 | 100% | 25 |

Head to head on the same input (98 pairs per agent):

| Agent | Judge | Skill better | Plain prompt better | Tie | Wilcoxon p |
| --- | --- | --- | --- | --- | --- |
| Claude | desklib v1.01 | 41 | 54 | 3 | 0.061 |
| Claude | Fakespot RoBERTa | 41 | 57 | 0 | 0.147 |
| Claude | Binoculars (Qwen2.5-1.5B) | 67 | 31 | 0 | < 0.001 |
| Claude | BERTimbau judge (trained here) | 31 | 60 | 7 | 0.009 |
| Claude | gate, failed checks | 39 | 1 | 58 | < 0.001 |
| Codex | desklib v1.01 | 61 | 37 | 0 | 0.005 |
| Codex | Fakespot RoBERTa | 39 | 59 | 0 | 0.045 |
| Codex | Binoculars (Qwen2.5-1.5B) | 61 | 37 | 0 | 0.008 |
| Codex | BERTimbau judge (trained here) | 74 | 21 | 3 | < 0.001 |
| Codex | gate, failed checks | 26 | 1 | 71 | < 0.001 |
<!-- /bench:b2 -->

What the tables say:

- The two classifiers and the BERT judge score both kinds of rewrite as less AI than the original. On desklib and Fakespot none of the rewrites gets near the human texts. Binoculars barely moves, since an LLM rewrite keeps perplexity low.
- Between the skill and the plain prompt, the detectors see close to a draw. Binoculars prefers the skill for both agents and desklib prefers it for Codex. Fakespot leans toward the plain prompt for Codex, and the BERT judge prefers the plain prompt for Claude and the skill for Codex. The effect sizes are small.
- The clear difference is in what a reader would catch. 98% of Claude's and 97% of Codex's skill rewrites pass the gate, against 58% and 71% with the plain prompt. The plain prompt brought in a name or number that was not in the input in 4% of Claude's texts and 2% of Codex's, and the skill runs brought in none. Both agents ran the gate in every skill run where their shell commands were recorded (153 of 196).
- Skill rewrites come out 8 to 13% shorter than the input, because filler goes.

So the gate and the detectors measure different things. Removing the habits a reader notices barely moves a neural detector, and a plain "sound human" prompt moves it just as far while making facts up. unslop is an editor, and it makes no promise about detectors.

### Can a detector trained here read Portuguese better?

The first benchmark left a gap: most Hub detectors sit near chance in Portuguese, and none of them was trained on it. So this project trained three models. One is the gate's AI-style score. The other two are fine-tuned detectors: [unslop-detector-base](https://huggingface.co/badmuriss/unslop-detector-base), from Fakespot RoBERTa, and [unslop-detector-large](https://huggingface.co/badmuriss/unslop-detector-large), from desklib. They learned from the DetectRL-X train split, Brazilian blog posts from 2019 and texts by Claude and Codex, with half of each target taken from three Hub detectors ([data](https://huggingface.co/datasets/badmuriss/unslop-detector-data)).

A model trained on our data will look good on our data, so a [protocol](bench/PROTOCOL.md) was written and hashed before training. It fixes the data, the settings, the thresholds and the test sets, and it commits to reporting whatever came out. The evaluation ran once, on three public sets that played no part in training: IberAuTexTification (Portuguese, 2023 models), [Samambas](https://huggingface.co/datasets/Samambas/Human_vs_AI_Portuguese) (Portuguese from ChatGPT, DeepSeek, Gemini and two open models, against books and Wikipedia) and the English test of [COLING 2025](https://huggingface.co/datasets/anyangsong/COLING2025-MGT-Detection-Task1).

<!-- bench:b3 -->
| Model | IberAuTexTification PT | Samambas PT | COLING 2025 EN | DetectRL-X PT * |
| --- | --- | --- | --- | --- |
| **unslop-detector-large** (desklib, fine-tuned here) | **0.826** (25%) | **0.960** (10%) | 0.959 (5%) | **1.000** (3%) |
| **unslop-detector-base** (Fakespot, fine-tuned here) | 0.749 (21%) | 0.925 (10%) | 0.957 (6%) | 0.999 (2%) |
| **unslop gate**, AI-style score (linear, trained here) | 0.632 (19%) | 0.846 (7%) | n/a | 0.999 (1%) |
| **unslop gate**, failed checks (rules, not trained) | 0.538 (0%) | 0.538 (0%) | 0.703 (1%) | 0.868 (1%) |
| tropa-mini (teacher) | 0.764 (20%) | 0.715 (12%) | 0.951 (9%) | 0.978 (1%) |
| desklib v1.01 (teacher, start of -large) | 0.785 (24%) | 0.774 (21%) | 0.938 (4%) | 0.866 (3%) |
| Fakespot RoBERTa (teacher, start of -base) | 0.704 (17%) | 0.714 (11%) | **0.966** (3%) | 0.920 (1%) |
| vanguard ModernBERT (no role in training) | 0.671 (12%) | 0.872 (2%) | 0.940 (8%) | 0.971 (5%) |
| tabularis ModernBERT (no role in training) | 0.716 (37%) | 0.810 (5%) | 0.899 (16%) | 0.915 (4%) |
| Binoculars, Qwen2.5-1.5B (no role in training) | 0.738 | 0.500 | 0.630 | 0.710 |

AUC, with the share of human texts flagged at the threshold fixed on validation in brackets (the target was 5%). Binoculars did not run on validation, so it has no threshold. \* Same source as the training data, shown for reference only.

| Samambas PT, AUC by AI source | unslop-detector-large | unslop-detector-base | gate AI-style score | desklib v1.01 | Fakespot | vanguard |
| --- | --- | --- | --- | --- | --- | --- |
| ChatGPT | **0.993** | 0.974 | 0.928 | 0.782 | 0.696 | 0.907 |
| DeepSeek | **0.970** | 0.953 | 0.854 | 0.674 | 0.602 | 0.894 |
| Gemini | **0.976** | 0.925 | 0.893 | 0.655 | 0.670 | 0.680 |
| dolphin-2.9-portuguese | **0.930** | 0.837 | 0.763 | 0.799 | 0.641 | 0.844 |
| portuguese_llava | 0.960 | **0.963** | 0.863 | 0.900 | 0.932 | 0.940 |
<!-- /bench:b3 -->

What the tables say:

- Fine-tuning paid off on new Portuguese text. On Samambas, which shares no source with the training data, the large model went from 0.774 to 0.960 and the base from 0.714 to 0.925. Both beat every detector in the table, including the two with no role in training. On IberAuTexTification the gains are smaller (0.785 to 0.826 and 0.704 to 0.749): short texts from 2023 models stay hard for every detector here.
- English held. The large model gained there too (0.938 to 0.959). The base lost a little (0.966 to 0.957).
- Thresholds do not travel. Each threshold was set to flag 5% of human texts in validation. On Samambas the fine-tuned models flag about 10% of the human texts, and on IberAuTexTification between 21% and 25%. The ranking holds up on new data and the cutoff does not, which is why the CLI and the Space show a score and never a verdict.
- The gate's AI-style score is 688 weights in plain Python and JavaScript. On Samambas it reaches 0.846, above four of the five Hub detectors, while flagging 7% of human texts. On IberAuTexTification it is weak (0.632). Counting failed checks stays near chance on both, as in the first benchmark: the rules answer a different question.
- On the DetectRL-X test split, same source as training, everything trained here scores between 0.999 and 1.000. That number shows fit. The columns to believe are the other three.

## The Brazilian Portuguese layer

`references/ptbr.md`, loaded automatically and mandatorily whenever the text is pt-br. This is the part that did not exist anywhere else.

The English lists are not a translation away from working in Portuguese. Their number one item, the em dash, is a stylistic preference in English. In Portuguese it is close to proof of authorship: the character is not on the Brazilian keyboard layout, so a Brazilian writing at speed produces commas, periods and parentheses, and almost never a travessão in the middle of a marketing sentence. Meanwhile the tells that actually give away pt-br AI text have no English counterpart at all.

Covered, each with a bad example, its fix and a severity level: travessão, the call center gerund (`estarei enviando`, `vamos estar acompanhando`), ceremonial openings (`no cenário atual`, `vale destacar`, `é importante ressaltar`), generic closings, empty urgency slogans and self-answering rhetorical questions, the crutch vocabulary cluster (`robusto`, `panorama`, `impulsionar`, `alavancar`, `potencializar`, `mergulhar`, `desvendar`, `ecossistema`), Title Case in a language that does not have title case, negative parallelism, forced triads, synonym rotation, reveal colons, the gerund tail that fakes analysis (`, reforçando a importância de`), vague attribution, stacked hedging and bureaucratic passive voice, emoji as a bullet marker, machine-translated corporate English, and invisible Unicode.

It also carries a register calibration section for Portuguese, because the common overcorrection is turning an institutional text into a WhatsApp message. More human does not mean more slang.

### Em português

Se você escreve em português e testou algum "humanizador", já viu o problema: as listas são traduzidas do inglês, ignoram o travessão e não sabem o que é `estarei enviando`. A camada `references/ptbr.md` é a régua pt-br que faltava, com exemplo ruim, correção e severidade em cada padrão. A varredura mecânica virou código: `python3 scripts/unslop_gate.py texto.md` aponta linha, padrão e trecho, e devolve erro quando alguma checagem falha.

## The two original layers, still here

**Surface.** Em dashes, `testament to`, rule of three, `It's not just X, it's Y`, curly quotes, `Certainly! Here's an overview`, bold-header bullet lists. Built from [Wikipedia's Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), assembled by the WikiProject AI Cleanup editors from thousands of real cases.

**Narrative.** What surface edits cannot reach, from [StoryScope](https://arxiv.org/abs/2604.03136):

- **Over-explaining the theme.** AI narrators state the moral 77% of the time. Humans, 52%.
- **Vague allusions.** Humans name real books, brands and places at nearly double the AI rate. AI reaches for `a popular streaming service` when it means Netflix.
- **Sensory over-writing.** AI renders emotion as body 81% of the time versus 38% for humans. Sometimes a person writes `she was scared` and moves on.
- **Tidy, linear plots.** Fewer subplots, protagonist-driven endings, everything resolved.
- **Low diversity.** The five models tested cluster tightly in one corner of narrative space. Human writing is measurably rarer.

Plus per-model fingerprints, because each model has its own habit: Claude keeps things reverent and quiet, GPT loves a dream sequence and secondhand gossip, Gemini defaults to bleak settings and outside-in description.

And the register gate that keeps it usable. The narrative layer was measured on fiction, so telling a B2B landing page to add an ambiguous ending would ruin it. Marketing copy gets only the universal signals. Long-form prose gets those plus structural variety, and storytelling gets everything.

## Files

```
SKILL.md                  orchestration, modes, gates, surface + narrative layers
eval.md                   20 binary checks, run on the skill's own output
references/ptbr.md        Brazilian Portuguese layer
references/rubrica.md     5 dimensions, 1 to 10, cut at 35/50
scripts/rules.json        the gate's rules, shared by both implementations
scripts/unslop_gate.py    the gate, Python standard library only
scripts/unslop_gate.mjs   the gate, Node and browser
scripts/ai_model.json     the gate's AI-style score, a linear model trained in bench/
scripts/unslop_detect.py  optional neural detector, ONNX on CPU
tests/                    behaviour tests, Python x JS parity, README dogfooding
bench/                    benchmarks: data prep, detectors, training, agent runs, results
space/                    the Hugging Face Space: gate, score and detector in the browser
```

## Dogfooding

The files enforce their own rules, and since v3 a test enforces them on this README: `tests/test_gate.py` runs the gate on it and fails the build on any finding. Examples of bad patterns live in code spans, which the gate skips. The v1 audit caught three things in the first draft of this file: an em dash splice in the opening, an `unslop stands as a comprehensive solution for` (inflated significance plus copula avoidance), and a closing paragraph about the future of authentic writing, which was deleted because the numbers already made the case. The v3 gate caught one more that had survived since v2: an em dash in the install line.

If you spot a tell that got through, that is a good bug. Open an issue.

## Credit

The two sources the content comes from:

- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), CC BY-SA 4.0. The surface layer is a derivative.
- Russell, Rajendhran, Pham, Iyyer, Wieting. *StoryScope: Investigating Idiosyncrasies in AI Fiction.* arXiv:2604.03136. [Code and data](https://github.com/jenna-russell/storyscope). The narrative layer, including every percentage quoted above.

Mechanics in v2 were inspired by three skills, none of whose text is reproduced here:


- [stop-slop](https://github.com/hardikpandya/stop-slop) by Hardik Pandya, for the scored rubric with a hard cut line instead of a checklist.
- [no-ai-slop](https://github.com/petergyang/no-ai-slop) by Peter Yang, for two ideas: a detect mode that must name the pattern and quote the line rather than guess, and keeping the eval in its own file so the skill can grade the edit it just made.
- [humanizer](https://github.com/blader/humanizer) by blader, for voice calibration from a pasted sample and for the rule that a rewrite may not introduce a fact the original did not have.

## License

CC BY-SA 4.0. The surface layer is a derivative of Wikipedia text, so the share-alike terms carry over to the whole work. Use it, fork it, ship it, keep the attribution.
