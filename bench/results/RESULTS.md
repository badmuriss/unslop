# Benchmark results

## Gate and detectors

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

## The skill as an editor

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

Left out of the table because they do not separate human from AI Portuguese (AUC below 0.65 in the first benchmark): Hello-SimpleAI RoBERTa, AICodexLab ModernBERT, Oxidane TMR.

## Detectors trained here, on held-out sets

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
