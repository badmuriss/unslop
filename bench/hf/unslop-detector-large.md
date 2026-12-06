---
license: mit
language:
  - pt
  - en
base_model: desklib/ai-text-detector-v1.01
pipeline_tag: text-classification
library_name: transformers
tags:
  - ai-text-detection
  - machine-generated-text
  - portuguese
  - deberta-v3
datasets:
  - badmuriss/unslop-detector-data
---

# unslop-detector-large

An AI-text detector for Brazilian Portuguese. It is [desklib's DeBERTa-v3-large detector](https://huggingface.co/desklib/ai-text-detector-v1.01), the most downloaded AI-text detector on the Hub, fine-tuned on about 45,000 Portuguese and English texts. 435M parameters, for GPU or patient CPU use. For the browser or a laptop, [unslop-detector-base](https://huggingface.co/badmuriss/unslop-detector-base) is the smaller sibling.

It belongs to [unslop](https://github.com/badmuriss/unslop), a writing skill for AI agents.

The score is a probability of style. It is not proof of authorship, and it should never be the reason to accuse someone of using AI.

## Results

| Test set | unslop-detector-large | desklib v1.01 (start) |
| --- | --- | --- |
| IberAuTexTification, Portuguese (2023 models, short texts) | 0.826 (25%) | 0.785 (24%) |
| Samambas, Portuguese (ChatGPT, DeepSeek, Gemini, two open models) | 0.960 (10%) | 0.774 (21%) |
| COLING 2025 Task 1, English | 0.959 (5%) | 0.938 (4%) |
| DetectRL-X test, Portuguese (same source as training) | 1.000 (3%) | 0.866 (3%) |

ROC-AUC, with the share of human texts flagged in brackets. The threshold was fixed on validation as the score that flags 5% of human texts there: P(AI) ≥ 0.277 in Portuguese and 0.490 in English. The first three sets played no part in training, checkpoint choice or thresholds, and the evaluation ran once. On Samambas, AUC by generator goes from 0.930 (dolphin-2.9-portuguese) to 0.993 (ChatGPT).

The threshold does not travel well. On new Portuguese text the model flags 10% to 25% of human texts instead of 5%. Use the score to rank texts and to find the paragraphs that read most like AI, and do not turn it into a yes or no.

The full comparison, with the gate and every other detector tested, is in the [unslop README](https://github.com/badmuriss/unslop#can-a-detector-trained-here-read-portuguese-better).

## Use

The model keeps desklib's architecture: DeBERTa-v3-large, mean pooling over tokens and one output logit. That class is not part of `transformers`, so define it before loading:

```python
import torch
import torch.nn as nn
from transformers import AutoConfig, AutoModel, AutoTokenizer, PreTrainedModel


class DesklibAIDetectionModel(PreTrainedModel):
    config_class = AutoConfig

    def __init__(self, config):
        super().__init__(config)
        self.model = AutoModel.from_config(config)
        self.classifier = nn.Linear(config.hidden_size, 1)
        self.post_init()

    def forward(self, input_ids, attention_mask):
        h = self.model(input_ids, attention_mask=attention_mask)[0]
        m = attention_mask.unsqueeze(-1).float()
        pooled = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
        return self.classifier(pooled).squeeze(-1)


repo = "badmuriss/unslop-detector-large"
tok = AutoTokenizer.from_pretrained(repo)
model = DesklibAIDetectionModel.from_pretrained(repo).eval()


def p_ai(texts):
    enc = tok(texts, truncation=True, max_length=512, padding=True, return_tensors="pt")
    with torch.inference_mode():
        return torch.sigmoid(model(enc["input_ids"], enc["attention_mask"])).tolist()


p_ai(["Seu texto aqui."])
```

The model reads 512 tokens, about 300 Portuguese words. For longer texts, split at sentence boundaries into pieces of up to 300 words, score each piece and average the scores weighted by word count.

From the unslop repository, `python3 scripts/unslop_detect.py texto.md --models unslop,unslop-large` puts it next to the base model.

## Training

The data is [unslop-detector-data](https://huggingface.co/datasets/badmuriss/unslop-detector-data). Portuguese human and AI texts from the DetectRL-X `train` split (DeepSeek-V3, Gemini 2.5 Flash, GPT-4o and Qwen-Max, seven variants including polishing, paraphrase and back-translation), an English slice of the same set, Brazilian blog posts from C4 (2019) as extra human text, and about 330 texts written by Claude Code and Codex CLI. Every text is a random crop of 40 to 400 words.

The target was 0.5 × the true label + 0.5 × the mean P(AI) of three popular detectors on the Hub (desklib v1.01, Fakespot RoBERTa and tropa-mini).

Settings: learning rate 1e-5, batch 16 (8 × 2 accumulation), 1 epoch, 512 tokens, 6% warmup, weight decay 0.01, bf16, gradient checkpointing, seed 2026. 8-bit AdamW and a frozen word-embedding matrix, so the run fits a 12 GB GPU shared with a desktop. Checkpoint with the lowest validation loss (step 1,500 of 2,829). About 80 minutes on one RTX 4070 SUPER.

On the validation split (2,270 texts, same sources as training) it reached AUC 0.9985 and 2.2% of human texts above 0.5. The starting model scored 0.820 and 11.8%.

Every choice above was written down in a [protocol](https://github.com/badmuriss/unslop/blob/main/bench/PROTOCOL.md) before training, together with the test sets and the rule that their numbers get reported whatever they are.

## Limits

- The human side of the training data mixes Brazilian and European Portuguese, while the AI side is almost all Brazilian. European spellings can pull a score toward human.
- Below 40 words there is too little signal. Treat those scores as noise.
- It measures style, not authorship. A person who writes in a formal, templated register can score high, and AI text edited by hand can score low.
- Half of the target came from three other detectors, so their blind spots are partly in this model too.
- Training covers 2024 and 2025 models. Text from newer models may score differently.

## License

MIT, the license of the base model. The data card lists the license of each training source.
