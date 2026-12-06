# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Static HTML, CSS and ES modules, served as a Hugging Face Static Space (`sdk: static`). No build step, no server.

## Users

- People who write in Brazilian Portuguese (blogs, posts, work text) and want to see whether a text reads as machine-written and what to fix.
- Recruiters and peers evaluating the author's AI engineering work: they look for method, external benchmarks and honest limits.
- Developers who want to use the skill, the gate or the detector: they look for install and usage snippets and links to code, model and dataset.

## Product Purpose

Paste a text and get, in the browser: the unslop gate's rule checks (U1 to U8, P1 to P8) with quoted findings and fixes, an AI-style score with per-paragraph heat, and, on demand, the score of a fine-tuned neural detector. Success: the writer knows which paragraphs and patterns to rework; an evaluator trusts the numbers because they come from external test sets.

## Positioning

Portuguese first. Everything runs on the visitor's machine, so no text leaves the browser. The rule checks name the pattern and quote the evidence, which a bare detector score cannot do. Benchmarks come from public sets that played no part in training (bench/PROTOCOL.md).

## Operating Context

Used next to a writing tool or an agent session: paste, check, rework, check again. The skill (SKILL.md) runs the same gate inside Claude Code, Codex and other agents.

## Capabilities and Constraints

- Gate: `unslop_gate.mjs` with `rules.json` and `ai_model.json`, about 150 KB, instant.
- Neural detector: `badmuriss/unslop-detector-base` in ONNX int8 via transformers.js, about 125 MB downloaded once on demand, cached by the browser.
- Interface in PT-BR by default with an EN toggle.
- A score is a probability of style, never proof of authorship; the page says so wherever a score appears.

## Brand Commitments

- Visual world of the author's site muriloo.dev (binding, chosen by the user): near-black background, off-white ink, muted gray, one mint accent, Bricolage Grotesque for display in lowercase, DM Sans for text, hairline rows.
- PT-BR copy follows unslop's own rules: no travessão, no negative parallelism, no call-center gerund, no crutch vocabulary.

## Evidence on Hand

- Benchmark results: `bench/results/external.json`, produced once by `bench/eval_external.py`. The page renders only what that file contains.
- No testimonials, users or press exist; none may be invented.

## Product Principles

1. Show the evidence: every flag quotes the text and names the rule.
2. Honest numbers: external sets first, limits stated next to the claims.
3. Local by default: nothing the visitor pastes leaves the page.
4. The tool disappears into the task: paste, check, read, fix.

## Accessibility & Inclusion

WCAG AA contrast on the dark theme, full keyboard use, results announced to screen readers.
