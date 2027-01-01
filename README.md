# Musaid (مساعد)

Customer support assistant that answers Arabic and English questions from an English-only knowledge base, with a public benchmark for doing it in Modern Standard Arabic (MSA), Gulf, Egyptian and mixed Arabic-English.

Many companies in the Gulf and Egypt write their help center in English, while their customers write in dialect. Musaid translates the question, finds the right English passages, and replies in the customer's language with the source shown beside the answer. The company here, Sahla Pay, is fictional.

## Results

Recall@5 on the same 24 test questions written in each variety:

| | English | MSA | Gulf | Egyptian | Code-switched | Gap to English |
|---|---|---|---|---|---|---|
| Multilingual search on the original question (bge-m3) | 0.694 | 0.569 | 0.556 | 0.444 | 0.632 | 14.4 points |
| **Musaid** | **0.722** | **0.722** | **0.715** | **0.688** | **0.722** | **1.0 point** |

On the full locked test set (238 queries):

| | Result | Target |
|---|---|---|
| Recall@10, all varieties | 0.847, against 0.747 for bge-m3 alone (p < 0.001) | |
| Recall@5, English / Arabic | 0.741 / 0.741 | 0.90 / 0.85, **missed** |
| Numbers, fees and deadlines present in the answer | 92.2% | 95%, **missed** |
| Reply in the customer's language | 100% | 98% |
| Hands over to a person when the help center has no answer | 30 of 30 | 80% |
| Response time, Arabic, 95th percentile | 2.3 s on a laptop CPU | under 4 s |
| Cost | about $0.29 per 1,000 questions | |

The configurations were chosen on separate dev queries and written down before the test set was used. Full tables, per-variety breakdowns and the misses are in [docs/RESULTS.md](docs/RESULTS.md).

## Key findings

- **Translate first, even with a multilingual model.** Translating the question before searching adds 0.080 recall@10 on test, mostly on dialect: Egyptian goes from 0.570 to 0.767 and Gulf from 0.679 to 0.833.
- **More retrievers didn't mean better results.** Adding keyword search to the translated search lowered recall, and a reranker was far too slow on a CPU for what it added.
- **Egyptian was the hardest variety**, before and after translation.
- **The glossary's effect isn't established.** 153 Arabic support terms in the translation prompt added 0.014 recall@10 on test (p = 0.15).

## How it works

```mermaid
flowchart LR
    Q[Customer question] --> R[Redact personal data]
    R --> L{Arabic letters?}
    L -- yes --> T[Translate to English<br/>with the glossary]
    L -- no --> S
    T --> S[bge-m3 search<br/>over English passages]
    S --> F[Drop superseded and<br/>wrong-country passages]
    F --> G[Write the reply<br/>from the top 5]
    G --> C{Citations, numbers<br/>and language OK?}
    C -- yes --> A[Answer with its source, or ask<br/>which country, or hand over]
    C -- no, retry once --> G
    C -- fails twice --> H[Hand over to a person]
```

Translation and replies use DeepSeek (`deepseek-flash`). Embeddings run locally. The reasons behind each choice are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Run it locally

**With Docker** (about 4 GB of free RAM). This starts the app, Postgres and Langfuse:

```bash
cp .env.example .env      # then add your DEEPSEEK_API_KEY
docker compose up -d      # the first start downloads the embedding model
```

Open http://localhost:8000. Langfuse is at http://localhost:3000 (login `admin@musaid.local` / `musaid-admin`).

**For development**, without Docker. You need [uv](https://docs.astral.sh/uv/) and Node 22:

```bash
cp .env.example .env                                       # add your DEEPSEEK_API_KEY
uv sync --group dense                                      # includes PyTorch; a CPU is enough
uv run --group dense uvicorn musaid.api.app:app --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev               # http://localhost:5173
```

Tests: `uv run pytest -m "not integration"`. The integration tests need the Docker services.

## The benchmark

| | Size | File |
|---|---|---|
| Knowledge base | 354 English articles, 600 passages | `data/kb/` |
| Glossary | 153 support terms, 846 Arabic forms | `data/glossary/glossary.jsonl` |
| Queries | 404 (166 dev, 238 test), 40 questions written in all five varieties | `data/eval/queries.jsonl` |

Distribution by variety, type and country is in [docs/EVAL_STATS.md](docs/EVAL_STATS.md), and labeling rules are in [docs/ANNOTATION.md](docs/ANNOTATION.md).

```bash
uv run python -m musaid.evaluation.compare --split test --against dense_bge_m3_raw   # tables from saved runs
uv run --group dense python -m musaid.evaluation.run dense_bge_m3_raw                # rerun one configuration on dev
uv run --group dense python -m musaid.evaluation.gate                                # the CI quality gate
uv run python -m musaid.glossary.overlap                                             # glossary and query overlap
```

Translations and replies are committed, so these need no API key.

## In production

- **Quality gate in CI.** Each push reruns retrieval on 60 dev queries and fails if recall@5, fact fidelity or faithfulness drops in any variety.
- **Guardrails.** Personal data is redacted before it reaches the model provider, there are rate and spending limits, and all 22 prompt-injection cases pass.
- **It degrades instead of failing.** Without translation it searches the original text. Without a reply it hands over, with the best passages attached.
- **Tracing** with Langfuse is built in, but hasn't been run against a live Langfuse server yet.

## Limitations

- **Most labels aren't independently checked.** Claude drafted the queries. A native Arabic speaker verified 50 of the 404, and Claude reviewed the other 354. Each query's `verified_by` field says which. No second annotator has labelled a sample yet.
- **The LLM judge isn't validated.** Its scores (94% correct, 99% faithful on test) are provisional until a person has labelled a 90-reply sample.
- **The glossary and queries share an author.** 71% of the Arabic-script test queries contain a glossary form word for word.
- **The knowledge base is mostly LLM-written.** 40 of the 200 help articles were rewritten by hand, and it's smaller than first planned (600 passages, not 1,000 or more).
- **Arabic replies sometimes show currency codes** ("SAR 15") instead of the Arabic name: 14 of 173 on test.
- **No public demo yet.**

Out of scope on purpose: Arabic knowledge base documents, fine-tuning, voice, and account actions.

## Repository layout

```
src/musaid/   lang · translate · glossary · ingest · retrieval · generation · evaluation · api · observability
eval/         saved runs, replies and translations
data/         kb · glossary · eval
docs/         decisions, results, annotation and style guides
frontend/     React + Tailwind
```
