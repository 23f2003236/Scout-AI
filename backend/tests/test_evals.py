"""Unit tests for Scout AI evaluation scoring metrics."""

from scout_ai.evals.run_evals import check_citations_grounded, compute_tool_accuracy


def test_compute_tool_accuracy():
    traces = [
        {"tool_name": "web_search", "status": "success"},
        {"tool_name": "calculator", "status": "retried"},
        {"tool_name": "web_fetch", "status": "failed"},
    ]
    assert compute_tool_accuracy(["web_search", "calculator"], traces) == 1.0
    assert compute_tool_accuracy(["web_search", "web_fetch"], traces) == 0.5


def test_citation_grounding_catches_hallucinated_urls():
    sources = [{"id": 1, "url": "https://render.com/docs/deploy-fastapi", "title": "Render"}]
    good_report = "Deploy on Render [1](https://render.com/docs/deploy-fastapi)."
    bad_report = "See https://invented-domain-example.org/pricing for details."

    assert check_citations_grounded(good_report, sources, require_sources=True) is True
    assert check_citations_grounded(bad_report, sources, require_sources=True) is False
    assert check_citations_grounded("No sources", [], require_sources=True) is False
