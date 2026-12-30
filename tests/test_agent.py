from app.judge import judge_company
from app.main import health


def test_health_endpoint():
    assert health() == {"status": "ok"}


def test_judge_handles_all_failed_signals():
    failed_signals = [
        {"source_type": "website_playwright", "source_url": "https://dead.example", "success": False, "payload": {}, "error": "Timeout"},
        {"source_type": "google_news_rss", "source_url": "", "success": False, "payload": {}, "error": "No news"},
        {"source_type": "github_public_api", "source_url": "", "success": False, "payload": {}, "error": "404"},
    ]
    verdict = judge_company("DeadCo", "https://dead.example", failed_signals)
    assert verdict["fit_call"] == "Poor Fit"
    assert verdict["confidence"] == 15
    assert len(verdict["evidence"]) == 3
    assert "DeadCo" in verdict["follow_up_question"] or "dead.example" in verdict["follow_up_question"]