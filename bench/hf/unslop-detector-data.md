---
license: other
license_name: mixed
license_link: https://huggingface.co/datasets/badmuriss/unslop-detector-data#licenses
language:
  - pt
  - en
task_categories:
  - text-classification
tags:
  - ai-text-detection
  - machine-generated-text
  - portuguese
size_categories:
  - 10K<n<100K
---

# unslop-detector-data

The training and validation data of [unslop-detector-base](https://huggingface.co/badmuriss/unslop-detector-base), [unslop-detector-large](https://huggingface.co/badmuriss/unslop-detector-large) and the AI-style score of the [unslop](https://github.com/badmuriss/unslop) gate. About 45,000 training and 2,300 validation texts, 79% Brazilian Portuguese and 21% English, labeled human (0) or AI (1).

Every text is a random crop of 40 to 400 words that starts and ends at a sentence boundary. Crops keep a model from learning where a text begins: in DetectRL-X, the AI side opens with a title glued to the body.

## Columns

| Column | Meaning |
| --- | --- |
| `text` | the crop |
| `label` | 0 human, 1 AI |
| `source` | origin and variant, such as `detectrl-x/polishing` or `agent/naive` |
| `model` | the generator, or `human` |
| `domain` | news, fiction, academic, web, SEO, wiki or blog |
| `lang` | `pt` or `en` |
| `words` | length of the crop |
| `p_fakespot_roberta`, `p_desklib_v1_01`, `p_tropa_mini` | P(AI) from three detectors on the Hub, used as soft targets |
| `license` | license of the source |

The training target was 0.5 × `label` + 0.5 × the mean of the three `p_` columns.

## Sources

| Source | Rows (train) | What it is |
| --- | --- | --- |
| DetectRL-X, Portuguese, `train` split | about 29,700 | Human texts and AI texts from DeepSeek-V3, Gemini 2.5 Flash, GPT-4o and Qwen-Max, in seven variants: plain generation, polishing, paraphrase, back-translation, condensing, expanding and short |
| DetectRL-X, English, `train` split | about 9,500 | A smaller slice, so detectors trained on English keep English |
| ptbr-blogs | about 5,700 | Brazilian blog posts from C4 (2019), before ChatGPT |
| Claude Code and Codex CLI | about 330 | Blog posts written from topic notes, and rewrites with a plain "make it sound more human" prompt |

The human side mixes Brazilian and European Portuguese (about 4% of human crops carry European spellings such as "facto" or "equipa", against 1% of AI crops).

## Licenses

Each row carries its source license.

- DetectRL-X ([WUJUNCHAO/DetectRL-X](https://huggingface.co/datasets/WUJUNCHAO/DetectRL-X)): MIT.
- ptbr-blogs ([dataseek/ptbr-blogs](https://huggingface.co/datasets/dataseek/ptbr-blogs)), derived from C4: ODC-BY. The underlying web text belongs to its authors.
- Claude and Codex texts: generated for this project.

## Not included

The evaluation sets (IberAuTexTification, Samambas, COLING 2025) stayed out of this data on purpose. See the [protocol](https://github.com/badmuriss/unslop/blob/main/bench/PROTOCOL.md).
