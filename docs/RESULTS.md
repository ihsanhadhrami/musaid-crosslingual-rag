# Results

How well does an English knowledge base answer Arabic questions, and which retrieval setup does it best? This page has the full tables. The short version is in the [README](../README.md), and decisions are in [DECISIONS.md](DECISIONS.md).

**How to read the numbers**

- **Test** is 238 locked queries, 208 of them with gold passages. The configurations to run were chosen on dev and committed first (ADR-017). Each ran once.
- **Dev** is 166 queries, 146 with gold passages. Everything was tuned here.
- Recall@k is the share of a query's gold passages found in the top k. Many queries have several gold passages, so recall@5 can be below 1 even when the answer was found.
- p-values come from a two-sided paired randomization test on recall@10, and aren't corrected for the number of comparisons.
- **Who checked the labels:** Claude drafted the queries. A native Arabic speaker verified 50 of the 404 (30 in test), and Claude reviewed the other 354 (ADR-014). That second check isn't independent.
- **The LLM judge isn't validated yet.** "Correct" and "faithful" below are provisional until a person has labelled the 90-reply calibration sheet.

## Retrieval on test

| Configuration | R@5 | R@10 | MRR@10 | English | MSA | Gulf | Egyptian | Code-sw. | ms/query | USD/1k |
|---|---|---|---|---|---|---|---|---|---|---|
| **Translate + glossary, bge-m3, metadata filter (#9b, production)** | **0.741** | **0.847** | 0.825 | 0.843 | 0.858 | 0.872 | 0.807 | 0.856 | 596 | 0.043 |
| Fusion, reranked with the glossary translation, metadata filter (#9a) | *running* | | | | | | | | | |
| Translate + glossary, bge-m3 (#8b) | 0.704 | 0.841 | 0.813 | 0.830 | 0.842 | 0.872 | 0.807 | 0.856 | 596 | 0.043 |
| Translate, bge-m3 (#5a) | 0.694 | 0.827 | 0.803 | 0.830 | 0.846 | 0.833 | 0.767 | 0.856 | 418 | 0.028 |
| Translate, hybrid BM25 + bge-m3 (#5) | 0.680 | 0.797 | 0.790 | 0.756 | 0.883 | 0.756 | 0.789 | 0.815 | 414 | 0.028 |
| bge-m3 on the original question (#2) | 0.615 | 0.747 | 0.728 | 0.830 | 0.796 | 0.679 | 0.570 | 0.824 | 240 | 0 |
| Translate, BM25 (#4) | 0.551 | 0.642 | 0.620 | 0.645 | 0.708 | 0.564 | 0.627 | 0.662 | 308 | 0.028 |
| BM25 on the original question (#1) | 0.256 | 0.306 | 0.281 | 0.645 | 0.000 | 0.000 | 0.000 | 0.779 | 0 | 0 |

Variety columns are recall@10 (English 54 queries, MSA 40, Gulf 39, Egyptian 38, code-switched 37). Latency is per query on a laptop CPU, averaged over every query including English, which skips translation. Cost is translation only.

**The two comparisons fixed in advance:**

| Recall@10, test | Difference | p |
|---|---|---|
| Production against bge-m3 on the original question | +0.100 | < 0.001 |
| Production against translate + bge-m3 (the previous production setup) | +0.020 | 0.025 |

English passed its check: 0.843 against 0.830.

### The cross-lingual gap

The same 24 questions written in every variety. The gap is English recall@5 minus the mean of the four Arabic varieties.

| Recall@5 | English | MSA | Gulf | Egyptian | Code-sw. | Gap |
|---|---|---|---|---|---|---|
| bge-m3 on the original question | 0.694 | 0.569 | 0.556 | 0.444 | 0.632 | **14.4 points** |
| Translate, bge-m3 | 0.694 | 0.681 | 0.660 | 0.611 | 0.646 | 4.5 points |
| Production | 0.722 | 0.722 | 0.715 | 0.688 | 0.722 | **1.0 point** |

### By question type (recall@10, test)

| Type | n | bge-m3, original question | Production |
|---|---|---|---|
| procedural | 19 | 0.974 | 0.974 |
| number-sensitive | 67 | 0.828 | 0.905 |
| factual | 24 | 0.819 | 0.875 |
| superseded trap | 11 | 0.758 | 0.849 |
| policy and eligibility | 22 | 0.553 | 0.841 |
| country-specific | 7 | 0.738 | 0.809 |
| ambiguous | 20 | 0.675 | 0.800 |
| multi-hop | 6 | 0.611 | 0.722 |
| troubleshooting | 32 | 0.589 | 0.693 |

Troubleshooting is the weakest type. It's also the one where BM25 helps: the translated hybrid reaches 0.865 there.

## Answers on test

Production retrieval, then `deepseek-flash` with the top 5 passages (prompt a3).

| Metric | Target | Test | Dev |
|---|---|---|---|
| Critical facts present (numbers, fees, deadlines) | ≥ 0.95 | **0.922** (missed) | 0.928 |
| Reply in the customer's language | ≥ 0.98 | 1.000 | 1.000 |
| Escalates when the KB has no answer | ≥ 0.80 | 1.000 (30 of 30) | 0.800 (16 of 20) |
| Asks which country when it matters | | 0.950 (19 of 20) | 1.000 (13 of 13) |
| Escalates when it could have answered | | 0.011 | 0.008 |
| Faithful (judge, provisional) | ≥ 0.90 | 0.989 | 1.000 |
| Correct, over all answerable questions (judge, provisional) | | 0.936 | 0.932 |

| Test | English | MSA | Gulf | Egyptian | Code-sw. |
|---|---|---|---|---|---|
| Critical facts present | 0.949 | 0.906 | 0.897 | 0.893 | 0.962 |
| Correct (judge, provisional) | 0.957 | 0.917 | 0.886 | 0.917 | 1.000 |

**All 12 missed facts come from three questions**, each asked in several varieties:

- **New phone, can't send money (4).** The passage with the 24-hour limit isn't in the top 5, so the reply is vague. This is a retrieval failure.
- **What do I need to verify my account? (4).** The reply explains where to tap but never says "Emirates ID". The question asks two things, and the second answer is incomplete.
- **Is my VPN the problem? (4).** The Arabic replies do say to turn the VPN off. The checker looks for the English words, so these are false misses. The metric wasn't changed after seeing test. Without them it would be 0.948.

Another 13 of the 167 facts can't be checked by rule (phrases that may be translated or reworded), and are left out of the 0.922.

14 of the 173 replies to Arabic questions contain a currency code ("SAR", "AED", "EGP") instead of the Arabic currency name.

## Service

`POST /ask` on a laptop CPU, 40 requests per row, no errors:

| Path | Requests at once | p50 | p95 |
|---|---|---|---|
| English | 1 | 0.9 s | 1.1 s |
| Arabic | 1 | 1.8 s | 2.3 s |
| English | 4 | 1.1 s | 1.5 s |
| Arabic | 4 | 1.9 s | 2.6 s |

The target was p95 under 4 s on the Arabic path. Translation and answer cost about $0.29 per 1,000 questions together. All 22 prompt-injection cases pass.

## Ablations on dev

All 17 configurations on the corrected labels, ordered by recall@10. "p" is against #5a.

| # | Configuration | R@5 | R@10 | MRR@10 | English | MSA | Gulf | Egyptian | Code-sw. | p | ms/query |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 9b | Translate + glossary, bge-m3, metadata filter | 0.759 | **0.861** | 0.841 | 0.847 | 0.818 | 0.872 | 0.884 | 0.906 | 0.012 | 720 |
| 9a | Fusion, reranked with the glossary translation, metadata filter | **0.782** | 0.851 | **0.878** | 0.877 | 0.849 | 0.828 | 0.833 | 0.855 | 0.265 | 102,154 |
| 8b | Translate + glossary, bge-m3 | 0.722 | 0.835 | 0.829 | 0.820 | 0.760 | 0.872 | 0.884 | 0.862 | 0.758 | 733 |
| 8a | Fusion, reranked with the glossary translation | 0.770 | 0.833 | 0.868 | 0.851 | 0.828 | 0.817 | 0.812 | 0.855 | 0.928 | 94,420 |
| 5a | Translate, bge-m3 | 0.726 | 0.831 | 0.822 | 0.820 | 0.760 | 0.850 | 0.862 | 0.891 | – | 761 |
| 7a | Fusion, reranked with the translation | 0.774 | 0.830 | 0.857 | 0.851 | 0.828 | 0.800 | 0.812 | 0.855 | 0.909 | 55,232 |
| 6b | Fusion, BM25 at half weight | 0.687 | 0.828 | 0.787 | 0.829 | 0.839 | 0.778 | 0.833 | 0.870 | 0.803 | 888 |
| 9 | Fusion, reranked with the original question, glossary, metadata filter | 0.702 | 0.808 | 0.795 | 0.877 | 0.807 | 0.706 | 0.804 | 0.833 | 0.234 | 47,607 |
| 6a | Fusion without BM25 | 0.694 | 0.802 | 0.804 | 0.820 | 0.786 | 0.806 | 0.754 | 0.841 | 0.058 | 880 |
| 6 | Fusion: bge-m3 (original) + BM25 (translated) + bge-m3 (translated) | 0.688 | 0.800 | 0.745 | 0.860 | 0.807 | 0.728 | 0.746 | 0.841 | 0.153 | 882 |
| 5 | Translate, hybrid BM25 + bge-m3 | 0.670 | 0.791 | 0.742 | 0.851 | 0.786 | 0.717 | 0.761 | 0.826 | 0.061 | 760 |
| 7 | Fusion, reranked with the original question | 0.687 | 0.791 | 0.774 | 0.851 | 0.786 | 0.700 | 0.768 | 0.841 | 0.030 | 40,641 |
| 8 | Fusion, reranked with the original question, glossary | 0.688 | 0.786 | 0.775 | 0.851 | 0.786 | 0.706 | 0.768 | 0.804 | 0.022 | 40,568 |
| 2 | bge-m3, original question | 0.634 | 0.745 | 0.761 | 0.820 | 0.760 | 0.644 | 0.638 | 0.841 | < 0.001 | 220 |
| 3 | multilingual-e5-large, original question | 0.544 | 0.665 | 0.724 | 0.781 | 0.698 | 0.578 | 0.514 | 0.696 | < 0.001 | 189 |
| 4 | Translate, BM25 | 0.491 | 0.604 | 0.589 | 0.570 | 0.661 | 0.533 | 0.580 | 0.696 | < 0.001 | 652 |
| 1 | BM25, original question | 0.193 | 0.241 | 0.253 | 0.570 | 0.016 | 0.000 | 0.000 | 0.565 | < 0.001 | 0 |

Reranker times were measured on a laptop CPU that was short of memory, so they say "too slow here", not how fast the model is on a GPU.

## What was learned

- **Translating first helps a strong multilingual model too.** bge-m3 is trained to match Arabic with English, yet translating the question first adds 0.080 recall@10 on test (p < 0.001). Most of it is dialect: Egyptian goes from 0.570 to 0.767 and Gulf from 0.679 to 0.833.
- **Egyptian was the hardest variety, and still is.** It has the lowest recall@10 before (0.570) and after (0.807).
- **Combining retrievers didn't help.** Without a reranker, every fusion landed at or below translated bge-m3 alone. Once translation has closed the gap, the weaker routes mostly add noise.
- **Rerank with the translation, not with the original question.** On dev the same reranker scores 0.830 with the translated question and 0.791 with the original (p < 0.001). It puts better passages at the very top, but it isn't worth about 100 seconds per query on a CPU.
- **The glossary's effect isn't established.** It adds 0.003 on dev (p = 0.76) and 0.014 on test (p = 0.15). The same author wrote the glossary and the queries, and 71% of the Arabic-script test queries contain a glossary form word for word, so even this may flatter it.
- **The metadata filter is cheap and mostly lifts the top 5.** It drops superseded and wrong-country passages. On test, recall@5 goes from 0.704 to 0.741. Its recall@10 gain is clear on dev (+0.026, p = 0.004) but not on test (+0.006, p = 0.13).

## Reproduce

```bash
uv sync --group dense
uv run python -m musaid.evaluation.compare --split test --against dense_bge_m3_raw
uv run python -m musaid.evaluation.compare --against dense_bge_m3_translated
uv run python -m musaid.glossary.overlap
```

Every run is in `eval/results/`, replies are in `eval/answers/` and translations are in `eval/translations/`. Scoring again needs no API key.
