# unslop benchmarks

Three questions, three benchmarks. Everything here runs locally, on Brazilian Portuguese text, against public data built for AI text detection.

1. **Does the gate see what detectors see?** The deterministic gate (`scripts/unslop_gate.py`) scores human and AI text from two public benchmarks. Five detectors from the Hugging Face Hub, a zero-shot Binoculars score and a Portuguese judge trained here run on the same texts.
2. **Does the skill make AI text read as human?** Claude Code and Codex CLI rewrite AI drafts twice: once with a plain "make it sound more human" prompt, once following the skill. The detectors above judge the output, and the gate checks that no fact went missing or appeared from nowhere.
3. **Do detectors trained here hold up on text they never saw?** The gate's AI-style score and two fine-tuned detectors, scored once on public test sets kept out of training, under a protocol written before training.

Results go to `bench/results/` and the summary tables in the main README come from `bench/report.py`.

## Data

| Set | Source | License | What we use |
| --- | --- | --- | --- |
| DetectRL-X | [WUJUNCHAO/DetectRL-X](https://huggingface.co/datasets/WUJUNCHAO/DetectRL-X), ACL 2026 | MIT | Portuguese records of the binary task, 3,000 human/AI pairs per split, in three variants: `general`, `polishing` (AI text polished by another LLM) and `zero_width_insertion` (AI text with invisible characters). AI side: DeepSeek-V3, Gemini 2.5 Flash, GPT-4o, Qwen-Max. Six domains: news, fiction, academic, web, SEO and wiki. |
| IberAuTexTification | [Genaios/iberautextification](https://huggingface.co/datasets/Genaios/iberautextification), IberLEF 2024 | CC BY-NC-ND 4.0 | Portuguese rows of subtask 1, test split, 1,500 per label. Short texts (median 69 words), how-to and chat domains, six older models anonymized as A to F. |

`prep_data.py` downloads and filters both sets into `$BENCH_DIR/data` (default `/data/ml/unslop-v3/bench`). No data from either set is committed here; only aggregate metrics are.

Calibration used only the DetectRL-X `train` split. The gate's rhythm thresholds (U6) and the severity of soft hyphens were set there, and every number in the README comes from `test`. Two later fixes, for dialogue dashes and for names at the start of a clause, came from reading false positives in the agent runs and follow Portuguese punctuation rules; nothing was tuned on `test` scores.

## Benchmark 1: gate and detectors

`score_gate.py` runs the gate on every text with `--lang pt` and records:

- ROC-AUC of the gate score (severity-weighted marks per 100 words) and of the number of failed checks;
- pairwise accuracy on DetectRL-X: for each human/AI pair on the same topic, how often the AI side gets the higher score;
- the share of texts that fail the gate, per label (a human text that fails is a false positive for a detector, but for a style gate it means the human writer has the tell too);
- per-rule prevalence in human and AI text.

`score_detectors.py` runs on the same texts:

| Name | Model | Notes |
| --- | --- | --- |
| `desklib-v1.01` | [desklib/ai-text-detector-v1.01](https://huggingface.co/desklib/ai-text-detector-v1.01) | DeBERTa-v3-large, English training data |
| `fakespot-roberta` | [fakespot-ai/roberta-base-ai-text-detection-v1](https://huggingface.co/fakespot-ai/roberta-base-ai-text-detection-v1) | English |
| `hello-simpleai-roberta` | [Hello-SimpleAI/chatgpt-detector-roberta](https://huggingface.co/Hello-SimpleAI/chatgpt-detector-roberta) | English, HC3 |
| `aicodexlab-modernbert` | [AICodexLab/answerdotai-ModernBERT-base-ai-detector](https://huggingface.co/AICodexLab/answerdotai-ModernBERT-base-ai-detector) | English, DAIGT |
| `oxidane-tmr` | [Oxidane/tmr-ai-text-detector](https://huggingface.co/Oxidane/tmr-ai-text-detector) | English |
| `binoculars-qwen2.5-1.5b` | Binoculars ([Hans et al., 2024](https://arxiv.org/abs/2401.12070)) with [Qwen2.5-1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B) as observer and [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) as performer | Zero-shot, multilingual base model |
| `judge-pt` | [BERTimbau base](https://huggingface.co/neuralmind/bert-base-portuguese-cased) fine-tuned by `train_judge.py` on DetectRL-X PT `train` (general and polishing) | Two epochs, 10% of pairs held out for validation |

Texts are truncated to each model's window (512 tokens, 768 for desklib).

## Benchmark 2: the skill as an editor

`run_skill_bench.py` builds the inputs and runs the agents:

1. **Inputs.** 38 AI texts from DetectRL-X PT `test`, spread across the six domains, plus 60 fresh drafts. For the drafts, 30 human texts from the same split were reduced to a neutral 10 to 25 word "spark" (topic and facts, no phrasing). Claude and Codex each wrote one text per spark, in the genre of the original, at about its length, with no tools and no style guidance. That gives 98 AI texts, each paired with the human text on the same topic.
2. **Rewrites.** Every input goes through four runs: Claude naive, Claude unslop, Codex naive, Codex unslop. 392 runs in total.
   - *naive*: "Rewrite the text in draft.md so it sounds more human and natural, the way a Brazilian would write it. Keep the facts and the approximate length."
   - *unslop*: the same task, but the agent reads `./unslop/SKILL.md` and follows EDIT mode. The skill folder is copied into the workspace, gate included.
3. **Agents.** `claude -p` with Sonnet, `--setting-sources project` and `--strict-mcp-config`, so no user memory, plugins or MCP servers reach the run. `codex exec` with gpt-6.2-sol at low reasoning effort, under its own `CODEX_HOME` with no skills, plugins or AGENTS.md. Asked before the run what they had loaded, Claude reported no skills and no user instructions, and Codex reported no skills, only its built-in system prompt.

`score_skill.py` scores six conditions: the human text, the AI original, and the four rewrites. Per condition:

- detector P(AI), mean and share at or above 0.5, and the mean Binoculars score;
- gate pass rate, failed checks and marks per 100 words;
- faithfulness: share of rewrites with a name or number that is not in the input (gate U2 with `--source`), share of the input's numbers that disappeared, and length ratio;
- how often the agent actually ran the gate, read from the shell commands it issued;
- wall time per run.

The unslop runs see the gate and are told to use it, so gate metrics favor them by design. The detectors never see the skill and are the independent judges.

Gate pass rates in the tables come from the gate without a source, the same for every row. The new-fact check (U2 with `--source`) is reported apart, as the share of rewrites with at least one name or number that is not in the input. It is automatic, so read it as a flag for review: an acronym for something the input spelled out counts too.

Two gate fixes came out of reading these runs, and both were applied before the final scoring: P1 now accepts dialogue dashes inside a dialogue line and before a speech verb, and U2 only treats a capitalized word as a name in the middle of a sentence. The agents in the skill runs used the earlier gate, which was stricter on both.

## Benchmark 3: trained detectors on unseen sets

Benchmark 1 showed most Hub detectors close to chance in Portuguese. This project trained three models to close that gap: a linear layer inside the gate and two fine-tuned detectors. A model trained on our data will look good on our data, so the rules came first. [`PROTOCOL.md`](PROTOCOL.md) was written and hashed before any training run. It fixes the training data, every setting, the test sets, the thresholds, and the rule that the README reports the numbers whatever they are.

**Training.**

- `prep_detector_data.py` builds about 45,000 training and 2,300 validation crops of 40 to 400 words: DetectRL-X Portuguese `train` in seven variants, an English slice of DetectRL-X, Brazilian blog posts from C4 (2019) and about 330 texts by Claude Code and Codex CLI (`gen_detector_drafts.py`). Published as [unslop-detector-data](https://huggingface.co/datasets/badmuriss/unslop-detector-data), with the license of each row.
- `score_teachers.py` scores every crop with desklib v1.01, Fakespot RoBERTa and tropa-mini. The target is 0.5 × the true label + 0.5 × their mean P(AI).
- `train_gate_model.py` fits the gate's linear layer (`scripts/ai_model.json`) on the gate's own features: word and bigram rates, sentence and word length statistics, punctuation and rule hits. Portuguese crops only.
- `train_detector.py base` fine-tunes Fakespot RoBERTa (125M) and `train_detector.py large` fine-tunes desklib DeBERTa-v3-large (435M). `export_onnx.py base` writes the int8 copy the Space and `unslop_detect.py` use.

**Test sets.** None of them feeds training, checkpoint choice or thresholds.

| Set | Source | License | What we use |
| --- | --- | --- | --- |
| IberAuTexTification PT | as in benchmark 1 | CC BY-NC-ND 4.0, evaluation only | 1,500 human and 1,500 AI texts from six 2023 models |
| Samambas PT | [Samambas/Human_vs_AI_Portuguese](https://huggingface.co/datasets/Samambas/Human_vs_AI_Portuguese) | Apache 2.0 | Every DeepSeek, ChatGPT and Gemini text with 40 or more words, 1,000 texts each from two open models (Dolphin and LLaVA), and 1,500 human texts from Portuguese books and Wikipedia |
| COLING 2025 EN | [COLING 2025 MGT Detection, Task 1](https://huggingface.co/datasets/anyangsong/COLING2025-MGT-Detection-Task1) | MIT | English test, 1,500 human and 1,500 AI texts sampled by label; 600 "human" rows that are AI text revised by people (MixSet) are left out |
| DetectRL-X `test` | as in benchmark 1 | MIT | Same generators and domains as training, so these numbers show fit and are reported apart |

**Judges.** The gate's rule checks and linear layer, the three teachers, three detectors with no role in training (vanguard ModernBERT, tabularis ModernBERT and Binoculars), and each fine-tuned model next to the model it started from.

**Metrics.** ROC-AUC; the share of AI texts detected at the validation threshold, the score that flags 5% of validation human texts, set per language; and the share of test human texts flagged at that threshold, which is the false positive rate on new data. Samambas and COLING also break AUC down by generator.

`eval_external.py` runs once on the frozen models. It records the SHA-256 of every model file and the Hub revision of every downloaded model, and it refuses a second run unless given `--new-version` with a reason; the old numbers stay in `results/external_history.jsonl`.

Two things happened along the way. The large model's optimizer changed to 8-bit AdamW with frozen word embeddings before training, as amendment 1 of the protocol, because full AdamW did not fit the shared 12 GB GPU. And the first large run stopped at step 500 when the process that launched it exited; it was restarted from scratch with the same settings and seed.

## Reproduce

```bash
python -m venv .venv && . .venv/bin/activate
pip install torch transformers accelerate scikit-learn ijson huggingface_hub sentencepiece protobuf pandas pyarrow
pip install bitsandbytes onnx onnxruntime tokenizers   # benchmark 3
python bench/prep_data.py                       # downloads and filters the data
python bench/score_gate.py                      # benchmark 1, gate
python bench/train_judge.py                     # Portuguese judge, about 15 minutes on a 12 GB GPU
python bench/score_detectors.py                 # benchmark 1, detectors
python bench/run_skill_bench.py select sparks drafts rewrite   # benchmark 2, about 500 agent runs
python bench/score_skill.py                     # benchmark 2, scoring
python bench/prep_detector_data.py              # benchmark 3, training data
python bench/score_teachers.py                  # benchmark 3, soft targets
python bench/train_gate_model.py features fit   # gate linear layer
python bench/train_detector.py base             # about 11 minutes on a 12 GB GPU
python bench/train_detector.py large            # about 80 minutes
python bench/export_onnx.py base                # ONNX int8 copy
python bench/prep_external.py samambas coling detectrl_en
python bench/eval_external.py                   # benchmark 3, once
python bench/report.py                          # tables for the README
```

Benchmark 2 needs `claude` and `codex` logged in. Runs are resumable: each stage skips what it already wrote.
