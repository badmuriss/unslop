---
title: unslop
emoji: 🔎
colorFrom: gray
colorTo: green
sdk: static
pinned: false
license: cc-by-sa-4.0
short_description: AI-text checker and detector for Portuguese, in-browser
models:
  - badmuriss/unslop-detector-base
---

# unslop

Paste a text and see what gives machine writing away, sentence by sentence. Everything runs in the browser.

- **Gate**: the unslop rule checks (chat artifacts, em dashes, call-center gerunds, crutch words, negative parallelism, flat rhythm and more), each finding quoted with a fix. JavaScript, about 150 KB, instant.
- **AI-style score**: a linear model inside the gate, trained to agree with three of the most downloaded AI-text detectors on the Hub. Per text and per paragraph, Portuguese only.
- **Neural detector**, on demand: [unslop-detector-base](https://huggingface.co/badmuriss/unslop-detector-base), Fakespot RoBERTa fine-tuned for Brazilian Portuguese, in ONNX int8 through transformers.js. About 125 MB, downloaded once.

Benchmarks come from public sets that played no part in training; see the [protocol](https://github.com/badmuriss/unslop/blob/main/bench/PROTOCOL.md).

A score is a probability of style, not proof of authorship.

Code: [github.com/badmuriss/unslop](https://github.com/badmuriss/unslop). Interface in Portuguese with an English toggle.
