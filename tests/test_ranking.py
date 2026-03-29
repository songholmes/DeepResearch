from deepresearch.pipeline.ranking import aggregate_search_results, normalize_url
from deepresearch.schemas import ResearchPlan, SearchResult, Subquestion


def test_normalize_url_strips_query_and_fragment() -> None:
    assert normalize_url("https://example.com/a/b/?x=1#frag") == "https://example.com/a/b"


def test_aggregate_search_results_deduplicates_and_rewards_multi_query_hits() -> None:
    plan = ResearchPlan(
        objective="Compare storage chemistries",
        subquestions=[Subquestion(id="SQ1", question="Cost trajectory", rationale="Cost matters", priority=4)],
        search_queries=["battery costs", "storage deployment"],
    )
    results = [
        SearchResult(
            query="battery costs",
            title="Battery cost outlook",
            url="https://example.com/report?a=1",
            snippet="Battery costs and deployment trends.",
            rank=1,
            provider_score=0.7,
        ),
        SearchResult(
            query="storage deployment",
            title="Battery cost outlook",
            url="https://example.com/report?a=2",
            snippet="Battery costs and deployment trends.",
            rank=3,
            provider_score=0.6,
        ),
        SearchResult(
            query="storage deployment",
            title="Unrelated result",
            url="https://other.com/post",
            snippet="Something else.",
            rank=1,
            provider_score=0.6,
        ),
    ]

    ranked = aggregate_search_results(results, question="How are battery costs changing?", plan=plan)

    assert len(ranked) == 2
    assert ranked[0].domain == "example.com"
    assert ranked[0].matched_queries == ["battery costs", "storage deployment"]

