from collections import Counter

from musaid.config import Settings
from musaid.evaluation.gate import PRODUCTION, ROOT, regressions, smoke_set, stale
from musaid.evaluation.harness import load_split
from musaid.evaluation.run import CONFIGS


def metrics(**kw):
    return {"recall@5": 0.9, "fidelity": 0.9, "faithfulness": 1.0, **kw}


def test_smoke_set_is_balanced_and_stable():
    dev = load_split(ROOT, "dev")
    smoke = smoke_set(dev)
    assert set(Counter(q.variety for q in smoke).values()) == {12} and len(smoke) == 60
    assert smoke == smoke_set(list(reversed(dev)))


def test_a_drop_in_one_variety_fails_even_if_overall_holds():
    base = {"overall": metrics(), "gulf": metrics()}
    assert regressions(base, base) == []
    one_query = {**base, "gulf": metrics(**{"recall@5": 0.9 - 1 / 12})}
    assert regressions(one_query, base) == []
    two_queries = {**base, "gulf": metrics(**{"recall@5": 0.9 - 2 / 12})}
    assert len(regressions(two_queries, base)) == 1
    assert regressions({**base, "gulf": metrics(fidelity=None)}, base)


def test_replies_from_an_old_prompt_are_stale():
    q = smoke_set(load_split(ROOT, "dev"))[:1]
    reply = {q[0].qid: {"prompt_sha": "old", "shown": []}}
    assert "prompt changed" in stale(q, {q[0].qid: {}}, reply)[0]
    assert "no committed reply" in stale(q, {}, {})[0]


def test_service_defaults_match_the_production_config():
    """The API must run what was evaluated."""
    s, config = Settings(_env_file=None), CONFIGS[PRODUCTION]
    has_filter = config["retriever"] == "metadata"
    base = config["base"] if has_filter else config
    assert (base["retriever"], base["query"]) == ("dense", "translated")
    assert s.musaid_translation_prompt == base["translator"]["prompt_version"]
    assert s.musaid_metadata_filter == has_filter
