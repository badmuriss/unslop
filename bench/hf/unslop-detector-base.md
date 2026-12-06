---
license: apache-2.0
language:
  - pt
  - en
base_model: fakespot-ai/roberta-base-ai-text-detection-v1
pipeline_tag: text-classification
library_name: transformers
tags:
  - ai-text-detection
  - machine-generated-text
  - portuguese
  - onnx
  - transformers.js
datasets:
  - badmuriss/unslop-detector-data
---

# unslop-detector-base

An AI-text detector for Brazilian Portuguese. It is [Fakespot's RoBERTa detector](https://huggingface.co/fakespot-ai/roberta-base-ai-text-detection-v1) fine-tuned on about 45,000 Portuguese and English texts, with English kept in the mix so it still works there. 125M parameters. An ONNX int8 copy (126 MB) runs in the browser with transformers.js and on CPU with onnxruntime.

It belongs to [unslop](https://github.com/badmuriss/unslop), a writing skill for AI agents, and runs the neural detector in the [unslop Space](https://huggingface.co/spaces/badmuriss/unslop).

The score is a probability of style. It is not proof of authorship, and it should never be the reason to accuse someone of using AI.

## Results

| Test set | unslop-detector-base | Fakespot RoBERTa (start) |
| --- | --- | --- |
| IberAuTexTification, Portuguese (2023 models, short texts) | 0.749 (21%) | 0.704 (17%) |
| Samambas, Portuguese (ChatGPT, DeepSeek, Gemini, two open models) | 0.925 (10%) | 0.714 (11%) |
| COLING 2025 Task 1, English | 0.957 (6%) | 0.966 (3%) |
| DetectRL-X test, Portuguese (same source as training) | 0.999 (2%) | 0.920 (1%) |

ROC-AUC, with the share of human texts flagged in brackets. The threshold was fixed on validation as the score that flags 5% of human texts there: P(AI) ≥ 0.285 in Portuguese and 0.539 in English. The first three sets played no part in training, checkpoint choice or thresholds, and the evaluation ran once. On Samambas, AUC by generator goes from 0.837 (dolphin-2.9-portuguese) to 0.974 (ChatGPT).

The threshold does not travel well. On new Portuguese text the model flags 10% to 21% of human texts instead of 5%. Use the score to rank texts and to find the paragraphs that read most like AI, and do not turn it into a yes or no.

The full comparison, with the gate and every other detector tested, is in the [unslop README](https://github.com/badmuriss/unslop#can-a-detector-trained-here-read-portuguese-better).

## Use

Python, with `transformers`:

```python
from transformers import pipeline

clf = pipeline("text-classification", model="badmuriss/unslop-detector-base", top_k=None)
clf("Seu texto aqui.", truncation=True, max_length=512)
# [[{'label': 'ai', 'score': ...}, {'label': 'human', 'score': ...}]]
```

JavaScript, in the browser or Node, with `@huggingface/transformers`:

```js
import { pipeline } from "@huggingface/transformers";

const clf = await pipeline("text-classification", "badmuriss/unslop-detector-base", { dtype: "q8" });
const out = await clf("Seu texto aqui.", { top_k: null });
```

Command line, from the unslop repository (onnxruntime and tokenizers, no torch):

```bash
python3 scripts/unslop_detect.py texto.md
```

The model reads 512 tokens, about 300 Portuguese words. For longer texts, split at sentence boundaries into pieces of up to 300 words, score each piece and average the scores weighted by word count. `unslop_detect.py` and the Space do this, and they also score each paragraph of 40 words or more.

## Training

The data is [unslop-detector-data](https://huggingface.co/datasets/badmuriss/unslop-detector-data). Portuguese human and AI texts from the DetectRL-X `train` split (DeepSeek-V3, Gemini 2.5 Flash, GPT-4o and Qwen-Max, seven variants including polishing, paraphrase and back-translation), an English slice of the same set, Brazilian blog posts from C4 (2019) as extra human text, and about 330 texts written by Claude Code and Codex CLI. Every text is a random crop of 40 to 400 words.

The target was 0.5 × the true label + 0.5 × the mean P(AI) of three popular detectors on the Hub (desklib v1.01, Fakespot RoBERTa and tropa-mini). The soft target keeps the model near what those detectors call AI while it learns Portuguese.

Settings: learning rate 2e-5, batch 16, 2 epochs, 512 tokens, 6% warmup, weight decay 0.01, bf16, seed 2026. Checkpoint with the lowest validation loss (step 4,000). About 11 minutes on one RTX 4070 SUPER.

On the validation split (2,270 texts, same sources as training) it reached AUC 0.993 and 4.2% of human texts above 0.5. The starting model scored 0.848 and 24.7%.

The ONNX copy uses dynamic int8 quantization of MatMul and Gather, per channel. On 400 validation texts, P(AI) moves 0.018 on average from the full model, and 99% of texts stay on the same side of 0.5.

Every choice above was written down in a [protocol](https://github.com/badmuriss/unslop/blob/main/bench/PROTOCOL.md) before training, together with the test sets and the rule that their numbers get reported whatever they are.

## Limits

- The human side of the training data mixes Brazilian and European Portuguese, while the AI side is almost all Brazilian. European spellings can pull a score toward human.
- Below 40 words there is too little signal. Treat those scores as noise.
- It measures style, not authorship. A person who writes in a formal, templated register can score high, and AI text edited by hand can score low.
- Half of the target came from three other detectors, so their blind spots are partly in this model too.
- Training covers 2024 and 2025 models. Text from newer models may score differently.

## License

Apache 2.0, the license of the base model. The data card lists the license of each training source.
