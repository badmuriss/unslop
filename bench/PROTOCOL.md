# Evaluation protocol for the trained detectors

Written before any training run of the gate's linear layer or of the fine-tuned detectors. Its purpose is to keep the numbers honest: a detector trained and tuned on our own data will score well on that data, so the claims in the README rest on sets that played no part in training, model selection or thresholds.

## What gets trained

| Model | Starts from | Size | Trained by |
| --- | --- | --- | --- |
| Gate linear layer (`scripts/ai_model.json`) | nothing, logistic regression on gate features | about 2,000 weights | `bench/train_gate_model.py` |
| unslop detector, base | [fakespot-ai/roberta-base-ai-text-detection-v1](https://huggingface.co/fakespot-ai/roberta-base-ai-text-detection-v1) (Apache 2.0) | 125M | `bench/train_detector.py base` |
| unslop detector, large | [desklib/ai-text-detector-v1.01](https://huggingface.co/desklib/ai-text-detector-v1.01) (MIT) | 435M | `bench/train_detector.py large` |

## Training data

Built by `bench/prep_detector_data.py`:

- DetectRL-X, `train` split only: Portuguese human texts and AI texts from the `general`, `polishing`, `decoder_paraphrasing`, `backtranslation`, `condensing`, `expanding` and `general_128` variants; a smaller English slice from `general`, `polishing` and `decoder_paraphrasing`, so the English base models do not forget English.
- Brazilian blog posts from C4 (2019), via `dataseek/ptbr-blogs`, as extra human text.
- Blog posts written by Claude and Codex from topic notes, plus rewrites with a plain "make it sound more human" prompt (`bench/gen_detector_drafts.py`).

Every text becomes a random crop of 40 to 400 words cut at sentence boundaries. A group-wise 5% of the data is the validation split.

Target for every model: 0.5 × true label + 0.5 × mean P(AI) of desklib v1.01, Fakespot and tropa-mini. The 0.5 weight is fixed here and will not be tuned.

## Fixed choices

- Base: learning rate 2e-5, batch 16, 2 epochs, 512 tokens, 6% warmup, weight decay 0.01, bf16, seed 2026.
- Large: learning rate 1e-5, batch 16 (8 × 2 accumulation), 1 epoch, 512 tokens, gradient checkpointing, otherwise as base.
- Checkpoint: lowest validation loss, checked every 500 steps.
- Gate linear layer: L1 strength picked from {0.05, 0.1, 0.2} on validation, then an L2 refit with C = 1.
- Thresholds: the score that flags 5% of validation human texts. Set on validation, never on a test set.

## Test sets

None of these feeds training, model selection or thresholds.

**External, Portuguese**
- IberAuTexTification, Portuguese subtask 1 test (CC BY-NC-ND 4.0, evaluation only): 1,500 human and 1,500 AI texts from six 2023 models.
- Samambas/Human_vs_AI_Portuguese (Apache 2.0), held out entirely: every DeepSeek, ChatGPT and Gemini text with 40+ words, 1,000 sampled texts from each of the two open models, and human text from Portuguese Wikipedia and books. Results also break down by AI source.

**External, English**
- COLING 2025 MGT Detection, Task 1, English test (MIT): a stratified sample of 1,500 human and 1,500 AI texts.

**Same source as training, reported apart**
- DetectRL-X `test` split: Portuguese `general`, `polishing` and `zero_width_insertion`, and an English `general` sample. The models saw other texts from the same generators and domains, so these numbers show fit, not generalization.

## Metrics

ROC-AUC; detection rate at the validation threshold; the share of test human texts flagged at that threshold (the real false positive rate on new data); share of human texts above 0.5.

Compared models: the gate's rule checks, the gate's linear layer, the three teachers, three detectors with no role in training (vanguard ModernBERT, tabularis ModernBERT, Binoculars), and the two fine-tuned detectors next to the models they started from.

## Rules for the run

1. `bench/eval_external.py` runs once on the frozen models and records the SHA-256 of every model file next to the scores.
2. The README reports those numbers whatever they are, including a fine-tuned model doing worse than its starting point.
3. Any change after the run (data, training, threshold) makes a new version. The new version is evaluated again and the old numbers stay in the results history.

## Known limits

- Off-the-shelf detectors may have seen COLING 2025 or IberAuTexTification in their own training. Our fine-tuned models did not.
- We looked at IberAuTexTification scores during benchmark 1, before this protocol. Nothing in the gate was tuned on them, and the gate rules are frozen for this run.

## Amendments

1. Before any training run (same day): the large model trains with 8-bit AdamW (bitsandbytes) and a frozen word-embedding matrix. Reason: the 12 GB GPU is shared with the desktop, and full AdamW on 435M parameters does not fit. No result had been seen when this changed.
