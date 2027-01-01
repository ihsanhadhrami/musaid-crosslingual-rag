# Architecture Decision Records

One short record per major choice. Format: context → decision → consequences.
Status is one of: Accepted, Superseded by ADR-N, Proposed.

---

## ADR-001: Repo layout and tooling

**Status:** Accepted (Phase 0)

**Context:** This is a one-person project that must be reproducible by reviewers and hiring managers.

**Decision:**
- Python 3.12, managed by `uv`; `uv.lock` is committed, and CI installs with `uv sync --locked`.
- `src/` layout (`src/musaid`), so tests run against the installed package and never against stray modules in the working directory.
- `ruff` handles both lint and formatting. `pytest` runs the tests. `pre-commit` runs the same checks locally.
- Tests marked `integration` need the Docker stack. Plain `pytest -m "not integration"` runs anywhere.

**Consequences:** One tool each for environment, lint and tests. Python is pinned to 3.12 because CAMeL Tools and parts of the ML stack lag behind new Python releases.

---

## ADR-002: Postgres + pgvector as the single store

**Status:** Accepted (Phase 0)

**Context:** Retrieval needs vectors, document metadata (country, effective date, superseded_by) and filtering on that metadata.

**Decision:** Use PostgreSQL 16 with pgvector (HNSW index). It holds documents, chunks, metadata and embeddings. Metadata filters are plain SQL `WHERE` clauses. BM25 runs in-process with `bm25s` over the same chunks.

**Consequences:** One database to run and back up, and joins between vectors and metadata are free. Qdrant stays available as an ablation or scale option. At 1–3k chunks, pgvector performance is a non-issue.

---

## ADR-003: Self-hosted Langfuse v3 for observability

**Status:** Accepted (Phase 0)

**Context:** Every request needs tracing: detected variety, query versions, retrieval results, scores, tokens, cost and latency. The data shouldn't have to leave the machine during development.

**Decision:** Run Langfuse v3 in Docker Compose: web, worker, its own Postgres, ClickHouse, Redis and MinIO. It gets a separate Postgres from the app DB, so Langfuse migrations never touch application data. Headless init (`LANGFUSE_INIT_*`) creates the project and API keys on first start, so `docker compose up` gives a working tracing endpoint with no clicking.

**Consequences:** The full stack needs roughly 4 GB of RAM. All ports bind to `127.0.0.1`. The default secrets are for development only and must be overridden in any deployment. Deployment may switch to Langfuse Cloud. That choice will be recorded as a new ADR.

---

## ADR-004: No LLM framework at the core

**Status:** Accepted (Phase 0)

**Context:** This project is evaluated in interviews, and every pipeline step must be explainable and individually ablatable.

**Decision:** Build the pipeline by hand: normalization, translation, retrieval, fusion, reranking and generation. Reimplementing one configuration in LlamaIndex or LangChain later is optional.

**Consequences:** More code to write, but full control over each ablation variable and no hidden prompts.

---

## ADR-005: KB authored as Markdown with fact placeholders

**Status:** Accepted (Phase 1)

**Context:** The KB needs the same value (a fee, a deadline) repeated across near-duplicate articles, fee schedules and country sections. A typo in one copy creates an accidental contradiction, and that silently corrupts the benchmark's gold answers (spec §10).

**Decision:**
- Articles are Markdown files with YAML front matter in `data/kb/articles/`, which are easy to rewrite by hand and review in diffs.
- Every governed value is a `{{fact_id}}` placeholder resolved from `data/kb/facts.csv` at build time.
- A literal amount or percentage in an article is a build error.
- Each fact has an effective date. Superseded values keep their own dated IDs, so archived articles render their old values.
- `python -m musaid.ingest.build` validates the KB and renders `kb.jsonl`, `chunks.jsonl` and `docs/KB_STATS.md`. CI fails if any of these are stale.

**Consequences:** Contradictions become impossible by construction, except where intended (archived articles). `facts.csv` doubles as the answer key for `critical_facts` and for the Phase 5 fidelity checker. The cost: authors write `{{fees.card_replacement.SA}}` instead of `SAR 25`, and worked examples with computed amounts are not allowed.

---

## ADR-006: Structure-aware chunking with country-tagged sections

**Status:** Accepted (Phase 1)

**Context:** Gold labels in the benchmark point at chunk IDs. Chunk boundaries therefore decide what counts as a correct retrieval, and must never cut a fee table or a procedure in half.

**Decision:**
- Split on `##`/`###` headings, then pack adjacent sections greedily: up to 400 tokens, stopping once a chunk reaches 200. Short trailing sections join the previous chunk.
- Tables and lists are atomic, together with a lead-in line ending in `:`.
- A heading that names a country (`## Egypt`) tags its chunk with that country. Sections for different countries are never packed together.
- The build fails if a heading tags a chunk with a country the article's `countries` don't include, for example `## Paying in Egypt` in a guide for travellers from Saudi Arabia and the UAE.
- Each chunk's `text` gets a prefix of title, section path and countries. The `body` without the prefix is what users see as the citation.
- Tokens are approximated as words plus punctuation, which is close enough for sizing.

**Consequences:** Country sections become separately retrievable and filterable, which ablation #10 needs. Chunk IDs (`kb-0071#c2`) are deterministic, and `body_sha1` detects when a chunk's content changes under an existing gold label. **The chunker must be frozen (`CHUNKER_VERSION`) before Phase 2 labeling starts.** Any later change requires re-checking labels whose `body_sha1` moved.

---

## ADR-007: Hand-rewrite 40 of the 200 articles, not all of them

**Status:** Accepted (Phase 1)

**Context:** The spec (Phase 1 step 3) calls for rewriting every LLM-drafted article by hand and injecting the mandatory mess, so the KB doesn't read as uniformly clean LLM text, which would inflate retrieval scores (spec §10). With 200 drafted articles and a 10–15 hours/week budget alongside a full-time job, a full rewrite would consume most of the remaining Phase 1 time and delay the benchmark (Phase 2), which is the project's centerpiece.

**Decision:**
- Rewrite and inject mess into **40 articles** (20%), marked `rewrite_target = yes` in `data/kb/inventory.csv`. The other 160 stay as LLM drafts (`status: draft`).
- The 40 are split across categories in the same proportions as the KB: account 6, transfers 8, refunds 6, cards 6, fees 4, security 4, troubleshooting 4, legal 2.
- Selection favours the articles the benchmark leans on hardest:
  - all four superseded pairs (kb-0034/0035, kb-0037/0038, kb-0071/0073, kb-0131/0134)
  - the main near-duplicate groups (kb-0007/0009, kb-0071/0072, kb-0010/0028/0140)
  - the strongest country-specific and buried-exception articles in each category
- `docs/KB_STATS.md` tracks progress against the 40 targets.

**Consequences:**
- 80% of the KB is unedited LLM text. This is a known limitation, and it's disclosed in the dataset card and the README's limitations section.
- The limitation is also measured. Since every article's rewrite status is known, the Phase 3–4 eval harness reports retrieval metrics separately for queries whose gold article is rewritten and queries whose gold article is a draft. A large gap means the drafts make retrieval artificially easy, and that becomes a reported finding rather than a hidden bias.
- The real-world sanity check (spec §5.6) carries more weight. It is the main evidence that results hold outside the KB we wrote.
- Gold labels must be checked against rendered text, which `body_sha1` already supports. A rewrite after labeling changes chunk hashes, so **rewrites of the 40 should be finished before Phase 2 labeling starts.**

---

## ADR-008: Grow the KB to about 1,000–1,200 chunks

**Status:** Accepted (Phase 1)

**Context:** The 200 help articles produce 222 chunks (about 50,000 tokens), against the spec's 1,000–3,000. Real help-center articles are short, so this is realistic per article, but the corpus as a whole is too small. With few candidates per query, retrieval is artificially easy and scores would be inflated (spec §10). Chunk size is already within the spec's 200–400 tokens (ADR-006), so growth has to come from more text, not smaller chunks: roughly 220,000–250,000 tokens in total.

**Decision:** Grow the KB in three stages. Each stage leaves a complete, usable KB.

| Stage | Content | Est. chunks |
|---|---|---|
| 1 | Long-form legal documents (`article_type: legal_document`, kb-0201..kb-0216): full Terms of Use, Card Terms, Privacy Notice, full Fees and Charges Schedule, dispute, AML, complaints and other policies, plus **archived 2025 editions** of the Terms, Card Terms and fee schedule | ~250 |
| 2 | Remittance corridor guides (e.g. Saudi Arabia/UAE to India, Pakistan, the Philippines, Egypt) and card-abroad travel guides | ~300 |
| 3 | Realistic noise: release notes, promotions (expired and current), service notices, money tips, glossary | ~300 |

- **Same rules as the rest of the KB:** governed values come from `facts.csv`, and validation is unchanged.
- **Archived editions are near-identical to the current ones.** They differ only in clauses whose facts changed, which makes them the hardest superseded-policy negatives in the benchmark.
- **Category shares in `KB_STATS.md` count help articles only.** Legal documents are listed separately, so the spec's category split still describes the help center.
- **Stop at about 1,000–1,200 chunks.** Beyond that, each extra chunk adds little retrieval difficulty for the authoring and review cost.

**Consequences:**
- The new text is LLM-drafted. It's outside the ADR-007 rewrite targets and disclosed the same way.
- Adding documents doesn't change existing chunk IDs, but it can create a second valid answer for a query. **Growth should finish before Phase 2 labeling**, so gold labels are complete.
- Legal documents let Phase 2 include hard queries whose only answer sits in a dense clause, for example governing language or liability caps.

### ADR-008 revision (Phase 1): stop at about 650–750 chunks

**Context:** Stage 1 added 95 chunks, not the ~250 estimated: the 16 legal documents came out at 3–21 chunks each. Reaching 1,000 chunks would need roughly 165,000–210,000 more tokens of drafted text, about seven times Stage 1, for diminishing gains in retrieval difficulty.

**Revised decision:** Stop growth at about **650–750 chunks**:

| Stage | Content | Est. chunks |
|---|---|---|
| 1 (done) | 16 legal documents, incl. archived editions | 95 (KB: 317) |
| 2 | Remittance corridor guides, card-abroad travel guides, life-event guides (`article_type: guide`) | ~230 |
| 3 | Small noise set: release notes, promotions, service notices | ~100 |

**Revised consequences:**
- The KB is below the spec's 1,000-chunk minimum. This is stated in the README's known limitations and in the dataset card, with the chunk count.
- The evidence that retrieval isn't artificially easy comes from three places: the rewritten-vs-draft comparison (ADR-007), the hard negatives (archived editions, near-duplicates, templated corridor guides), and the real-world sanity check (spec §5.6).
- Growth can resume later without breaking existing gold labels, because new documents only add chunks. Doing so would require re-checking gold completeness for affected queries.

### ADR-008 outcome (end of Phase 1): 600 chunks

| Stage | Content | Articles | Chunks added | KB total |
|---|---|---:|---:|---:|
| Start | 200 help articles | 200 | | 222 |
| 1 | Legal documents, incl. archived editions | 16 | 95 | 317 |
| 2 | Corridor, travel and life-event guides | 45 | 162 | 479 |
| Rewrites | 40 hand rewrites (ADR-007), chunker v3 (ADR-009) | | +1 | 480 |
| 3 | 18 release notes, 21 service notices, 12 announcements, 15 offers (`article_type: announcement`); glossary, 16 money tips, 10 explainers (`guide`) | 93 | 120 | **600** |

**Why we stopped at 600, not 650:** Stage 3 content is short by nature, and most notices and offers fit in a single chunk, so each extra chunk now costs a whole extra article. The last 50 chunks would have been about 35 more filler articles, adding little retrieval difficulty. The noise set already does its job. It adds dated, near-duplicate and expired content (offers that ended, the March 2026 release note restating fee changes, holiday notices repeating transfer times), and those chunks compete with the real answers.

**Consequence:** the dataset card and README report 354 articles and 600 chunks. Stage 3 added 52 `promo.*` facts to `facts.csv`, and all governed values in the noise set use placeholders like the rest of the KB.

## ADR-009: Chunker frozen at v3 for Phase 2

**Status:** Accepted (end of Phase 1)

**Context:** ADR-006 requires the chunker to be frozen before Phase 2 labeling, because gold labels point at chunk IDs. A 30-chunk inspection (`build sample 30 --seed 2026`) found two v2 defects:
- A heading with no text of its own, such as "## 9. Fees and exchange rates" directly before "### 9.1", was dropped. Its words never reached any chunk.
- A chunk packing several subsections of one parent (9.1–9.3) got only the article's section path, not the parent heading.

The same inspection found three content problems, fixed in the articles: a repeated rendered value in kb-0249, a templated currency phrase in kb-0235, and kb-0208's `section_path` splitting at a comma.

**Decision:** Fix both defects as chunker v3 and freeze it:
- An empty heading is carried into its first subsection, never into a sibling.
- A packed chunk's section path is the parent headings its sections share.

`CHUNKER_VERSION` is printed in `KB_STATS.md`, so `build --check` in CI fails if chunking changes without the outputs being regenerated.

**Consequences:**
- From here, any change to `chunking.py` that alters chunk boundaries, IDs or bodies requires re-checking every gold label whose `body_sha1` changed.
- Deliberate small chunks remain. Country-tagged sections, such as a single Egypt table, aren't packed with other countries' sections, and short service notices fit in one small chunk: 59 of the final 600 chunks are under 100 tokens. This is intended (ADR-006). It is the price of country filtering, and it is realistic for a help center.
- Article edits after labeling begins follow the same rule: check the labels whose `body_sha1` moved.

## ADR-010: Most gold answers come from the 40 rewritten articles

**Status:** Accepted (planned for Phase 2, not started)

**Context:** Phase 2 needs at least 450 labeled queries, and labeling is the slowest part of the project. Only 40 of the 354 articles are rewritten by hand (ADR-007). ADR-007 already requires the eval harness to report results separately for rewritten and draft gold articles, and that comparison needs enough queries on both sides.

**Decision:**
- About **70% of answerable queries** have their gold answer in one of the 40 rewritten articles (`status: rewritten`, 50 chunks). About **30%** have it in draft articles: help drafts, legal documents, guides and announcements.
- **Retrieval always searches the full KB** of 600 chunks. The split only decides where gold answers sit, never what the system can see.
- Unanswerable and ambiguous queries aren't counted in the split.
- A query's group comes from its first gold chunk. A multi-hop query whose gold chunks span both groups is tagged `mixed` and reported on its own.
- Most intents in the parallel subset (spec §5.4) are drawn from the rewritten articles.

**Consequences:**
- Labeling is faster. You know the 40 rewritten articles well, and their 50 chunks are where most gold labels point.
- About 5–6 queries point at each rewritten chunk on average. This is fine for cross-variety comparison, where the parallel subset deliberately repeats intents. Watch that no single chunk dominates the test set.
- The draft side (~30%, about 120 queries) is still large enough for the rewritten-vs-draft comparison in ADR-007.
- Superseded-policy traps mostly use the four rewritten pairs. Other old editions (Terms, Card Terms, fee schedule) are drafts and serve as hard negatives.

## ADR-011: The glossary is written in YAML and checked against the KB

**Status:** Accepted

**Context:** Phase 2 needs a glossary of at least 150 entries (spec §5.3) that the query translator will be given (ablation #8). A glossary entry is only useful if its English side is a word the retriever can match. Hand-editing Arabic inside JSONL lines is also error-prone.

**Decision:**
- Entries are written by hand in `data/glossary/source/*.yaml`, one file per category. `python -m musaid.glossary.build` validates them and writes `data/glossary/glossary.jsonl`. CI fails if the output is stale, the same way it does for the KB.
- Each entry keeps the spec schema (`kb_term` plus `variants` for `msa`, `gulf`, `levantine_egyptian`, `arabizi`) and adds `concept_id`, `category`, optional `kb_aliases` and `notes`.
- `kb_term` and every alias must appear as whole words in the KB text. Every variety needs at least one form. MSA and dialect forms must be in Arabic script only; Arabizi forms must be lowercase Latin letters and digits.
- Duplicates are found after light Arabic folding (hamza forms, alef maqsura, ta marbuta, diacritics). A repeat inside one entry is an error. A form shared by two concepts is a warning, because real customer words can be ambiguous.
- Levantine and Egyptian share one list, as in the spec. `notes` says which dialect a form belongs to when that matters.

**Amended by ADR-013:** the `arabizi` variants are removed. The `levantine_egyptian` key stays as it is.

**Consequences:**
- The translator never gets pointed at English the KB doesn't use.
- Folding here is deliberately light. The full query normalizer (CAMeL Tools) comes in Phase 4 and isn't needed to keep the glossary clean.

## ADR-012: How the dev/test split is drawn and locked

**Status:** Accepted

**Context:** The spec asks for 275 locked test queries and a dev set for tuning (§5.4). A careless split leaks answers: the six versions of a parallel intent, or two paraphrases of one question, would let a configuration tuned on dev see the test question in another variety. Small strata (one multi-hop group, four superseded-trap groups) are easy to lose entirely from one side.

**Decision:**
- Split units: a parallel group (6 queries) moves as one unit, and so do queries tied with `split_with`. Everything else is a single-query unit.
- 24 of the 40 parallel groups and 131 single queries go to test (275 in all); the other 187 queries are dev.
- Parallel groups are stratified by gold source; single queries by type and gold source. Inside each stratum, units are interleaved in proportion to their sub-group (type for groups, variety for singles), so every type, variety and gold source lands at 52–64% test against 59.5% overall.
- Order within a stratum comes from SHA-256 of a fixed seed and the qid, so the split is reproducible and doesn't depend on file order.
- `data/eval/split.json` is append-only: a new query joins its unit's split, or dev once the test set is locked.
- `python -m musaid.benchmark.split lock` refuses to run until `build --final` is clean (every query verified). It then records the SHA-256 of `test.jsonl` and the `body_sha1` of every gold chunk in `test.lock.json`. From then on the build, and so CI, fails if either changes.

**Consequences:**
- No intent appears in both dev and test, in any variety.
- The single multi-hop parallel group lands wholly in one split (test). Dev keeps one single multi-hop query, which is thin; results on multi-hop are reported from test only.
- Fixing a test label after locking takes an ADR and a deliberate re-lock, which is the point.
- **Amended by ADR-013:** 58 Arabizi queries were removed before the lock (37 test, 21 dev), so test is 238 and dev 166. No remaining query changed sides.

## ADR-013: Drop Arabizi and Levantine; the dialect variety is Egyptian

**Status:** Accepted (2026-11-15)

**Context:** The spec covered six query varieties: English, MSA, Gulf, Levantine/Egyptian, code-switched and Arabizi. The project is narrowing to Arabic-script queries over the English KB. Splitting Levantine from Egyptian was considered, but labeling the 68 `levantine_egyptian` queries showed about 66 are Egyptian and only one or two are Levantine, too few to measure.

**Decision:**
- Query varieties are `english`, `msa`, `gulf`, `egyptian` and `code_switched`.
- The 58 Arabizi queries are deleted. Their qids are retired, never reused. They are also removed from `split.json`, the one deliberate exception to its append-only rule, made before the lock.
- `levantine_egyptian` is renamed `egyptian`. q-0070, the one query built around a Levantine word (قديش), is reworded into Egyptian. Borrowed Levantine words inside otherwise Egyptian queries stay (Rulings log, 2026-11-14).
- Each parallel group has five versions, so the parallel subset is 200 queries. Target shares for the other queries are the spec's, with Arabizi's 8% rescaled across the rest: English 33%, MSA 22%, Gulf 19%, Egyptian 13%, code-switched 13%.
- The glossary drops its `arabizi` forms. Its `levantine_egyptian` key stays: Levantine forms do no harm in a translation prompt, and splitting 307 forms by dialect isn't worth the work.
- The Arabizi-transliteration ablation (#9) is removed, and the metadata ablation becomes #9.
- KB article kb-0309 still says agents understand Arabizi. KB content is the fictional company's, not the benchmark's scope, and the chunker is frozen (ADR-009).

**Consequences:**
- 404 queries: test 238, dev 166. The benchmark is below the spec's 450; that target counted Arabizi.
- Results from before this ADR aren't comparable to later ones. The Phase 3 baselines and ablation #3 were rerun on the new dev set.
- The weakest variety is no longer Arabizi, so the headline gap is dialect (Gulf, Egyptian) against MSA and English.
- The agreement sample was redrawn (the sheet was still blank).

## ADR-014: Claude reviewed the remaining queries, and each label says who checked it

**Status:** Accepted (2026-12-30)

**Context:** The plan was for the author, a native Arabic speaker, to verify all 404 Claude-drafted queries. 50 were recorded as verified (`parallel_01`). To save time, the author asked Claude to review the other 354 and to go on from there.

**Decision:**
- Claude read every query, its gold chunks in full and the closest competing chunks, and applied docs/ANNOTATION.md. For the `not_in_kb` queries it searched the KB text for the topic.
- Every query carries `verified_by: human` or `verified_by: claude`, also in the published files. The build fails if a verified query doesn't say who checked it. No Claude-reviewed query may be described as human-verified.
- Changes to the 354: 99 gold sets. Nearly all were missing equivalents under §5 rule 3 (another chunk that also fully answers the query). Three reference answers were corrected: q-0264 and q-0278 (hotels can hold money for up to 30 calendar days, not 7) and q-0348. q-0348 also moved from `multi_hop` to `policy_eligibility`, because one chunk answers it.
- No Arabic wording was changed. Claude found nothing that looked like a typo, but its ear for dialect isn't a native speaker's.
- The designs of ablations #8 (glossary prompt) and #9 (metadata rules) were committed (25d5146) before Claude read any test query for this review.
- The test set is locked on these labels.

**Consequences:**
- **The check isn't independent.** Claude drafted and reviewed the same labels, so shared blind spots survive. The second-annotator agreement check (ANNOTATION.md §14) is still open and matters more now.
- Results on the 50 human-verified queries can be computed separately through `verified_by`.
- Dev results from before this ADR used the old labels. All dev rows are rerun on the new ones.
- Dev no longer has a multi-hop query; multi-hop is reported from test only.
- If the author later verifies more queries, `verified_by` changes to `human`. In the test set that takes a re-lock with an ADR, as ADR-012 says.

## ADR-015: How answers are generated and checked

**Status:** Accepted (2026-12-30)

**Context:** Phase 5 needs grounded replies in the customer's language, clarifying questions and escalation. The spec suggests a frontier model such as Claude Sonnet for generation. The project only has a DeepSeek key.

**Decision:**
- **One call decides and writes.** `deepseek-flash` gets the top 5 chunks and returns JSON: an action (answer, clarify or escalate), the reply and the cited chunk IDs. This keeps the Arabic path to two LLM calls: translation and generation.
- **Arabic questions get clear, friendly MSA**, also when they are in dialect. It reads naturally in all three countries, and the author can check it. Code-switched questions count as Arabic.
- **Digits are always Western** (0-9). **Button and menu names stay in English**, in quotes, as the KB writes them.
- **Rules check every answer before it is returned:** cited IDs were in the passages, every number is in a cited passage or the question, and the language matches. A failed answer goes back to the model once with the problems listed. If it fails again, the case is escalated.
- "Days" doesn't pass for "business days" in the number check.
- **Customer country:** a country named in the message wins over the app's country setting. With neither, it is unknown, and dialect is never used to guess it.
- **LLM judge:** `deepseek-v4-pro` grades faithfulness and correctness against the reference answer.

**Prompt history (dev, translate + bge-m3 retrieval):** three versions were tried and a3 is frozen. a1 asked for the country too often. a2 went too far the other way and listed all three countries instead of asking (clarification 1.00 → 0.62). a3 separates "the value asked for differs by country" from "a detail in the answer differs by country".

**Consequences:**
- The judge and the generator come from the same vendor, and the judge isn't validated yet: it needs 80-100 human labels (`data/eval/judge_calibration.yaml`). Until then its numbers are provisional.
- Two "unanswerable" dev queries (q-0432, q-0436) get replies that the KB partly supports. The labels stay: gold isn't changed after seeing a system's output.

## ADR-016: The service, its guardrails and the CI gate

**Status:** Accepted (2026-12-30)

**Decision:**
- **The API runs what was evaluated.** `musaid.service` uses the same translation, retrieval and generation code as the offline runs, and a test fails if its defaults differ from the production config named in `musaid.evaluation.gate`.
- **Vectors are searched in memory by default.** With 600 chunks, exact search needs no index. `MUSAID_STORE=pgvector` searches in Postgres instead, for a larger KB or several API processes.
- **It degrades instead of failing.** If translation fails, the original text is searched directly. If generation fails, the case is escalated with the best passages attached.
- **Personal data is redacted before the model provider, the traces or the feedback file see it:** emails, phones, IBANs, cards and national IDs.
- **Demo limits:** a per-IP rate limit and a daily spending cap, both in memory, so they hold per process and reset on restart.
- **Clarifying questions show country buttons** that ask the same question again with the country set. Requests don't share a conversation.
- **The CI gate needs no API key.** It retrieves for real over 60 dev queries (12 per variety) using the committed translations, and scores the committed replies. Replies made with an old prompt or for other passages fail as stale. One query may flip per variety; two may not.

**Consequences:**
- The gate can't see a change in DeepSeek itself, because CI never calls it.
- The gate queries are dev queries, so the gate shows regressions, not quality.

## ADR-017: What runs on the test set, chosen on dev

**Status:** Accepted (2026-12-31), committed before any test run

**Context:** The spec asks for the top 3 dev configurations to run once on the locked test set, and its definition of done asks for at least 8 configurations in the test table. All 16 dev configurations and BM25 on the raw query are scored on the corrected labels (146 dev queries).

**Decision:**
- **The top 3 are picked by dev recall@10**, the primary metric:

| Configuration | Recall@5 | Recall@10 | MRR@10 | Seconds per query (laptop CPU) |
|---|---|---|---|---|
| `dense_bge_m3_translated_glossary_metadata` (#9b) | 0.759 | **0.861** | 0.841 | 0.7 |
| `multiquery_fusion_rerank_translated_glossary_metadata` (#9a) | **0.782** | 0.851 | **0.878** | about 100 |
| `dense_bge_m3_translated_glossary` (#8b) | 0.722 | 0.835 | 0.829 | 0.7 |

- **Five reference rows run with them**, to show where the gain comes from. None of them can become production because of its test score: `bm25_raw`, `dense_bge_m3_raw`, `bm25_translated`, `hybrid_translated` and `dense_bge_m3_translated` (5a).
- **#9b is the production candidate.** It has the best dev recall@10. #9a is about even with it but far too slow on this hardware.
- **Test confirms the choice; it doesn't remake it.** The two main comparisons are #9b against `dense_bge_m3_raw` and #9b against 5a, on recall@10 with the paired randomization test. All other p-values are exploratory and uncorrected.
- **English check:** if #9b's English recall@10 on test is more than 0.02 below `dense_bge_m3_raw`, it doesn't go to production without a new ADR.
- Each configuration runs once. A run is repeated only if it crashes or a bug is found, and that is reported.
- **Reported:** the #9a test run was started three times. The first stopped when the laptop went to sleep, before any score was saved. The second was stopped after two queries to free memory it was wasting. No test metric existed or was looked at, and the third run reuses the second's saved scores.

**Glossary overlap, measured first** (`python -m musaid.glossary.overlap`): the same author drafted the queries and the glossary, and it shows. 81% of the Arabic-script dev queries and 71% of the test ones contain a glossary form word for word; 36% and 29% contain a form of two or more words. On dev the glossary prompt alone gives no measurable gain in either group (#8b against 5a: +0.009 with overlap, p = 0.52; −0.017 without, n = 20, p = 1.00). Any glossary gain on test has to be read with this overlap in mind.

## ADR-018: Production is translate with the glossary, bge-m3, then the metadata filter

**Status:** Accepted (2026-12-31)

**Context:** ADR-017 named #9b the production candidate and set the checks it had to pass on test.

**Decision:** `dense_bge_m3_translated_glossary_metadata` (#9b) is production.
- **Against raw bge-m3 on test:** recall@10 0.847 against 0.747 (p < 0.001).
- **Against the previous production setup (5a):** 0.847 against 0.827 (p = 0.025).
- **English check passed:** 0.843 against 0.830 for raw bge-m3.
- The CI gate's baseline is rewritten for the new setup. Before that, the new setup passed against the old baseline: overall recall@5 went from 0.700 to 0.739, and no variety dropped.

The switch was made before the reranker configuration (#9a) had run on test. ADR-017 allows that, because #9a can't become production from its test score.

**Consequences:**
- The glossary's own share of the gain isn't established: #8b against 5a is +0.014 on test (p = 0.15). The filter's part is small in recall@10 and larger in recall@5 (0.704 to 0.741).
- The glossary makes the translation prompt longer, so translation costs more per query.
