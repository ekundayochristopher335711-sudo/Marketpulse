import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from backend.app import main
from backend.app.schemas import AnalysisCategory, MarketAnalysisRequest


def make_payload() -> MarketAnalysisRequest:
    return MarketAnalysisRequest(
        listing_count=3,
        median_asking_price_ngn=300000,
        price_reductions=1,
        engagement_records=2,
        categories=[
            AnalysisCategory(
                name="Phones",
                listing_count=3,
                median_asking_price_ngn=300000,
                price_reductions=1,
                engagement_records=2,
            )
        ],
    )


class AnalysisEndpointTests(unittest.TestCase):
    def test_analysis_requires_backend_configuration(self) -> None:
        with (
            patch.object(main, "OPENAI_API_KEY", ""),
            patch.object(main, "OPENAI_MODEL", ""),
        ):
            with self.assertRaises(HTTPException) as error:
                main.require_ai_user()
        self.assertEqual(error.exception.status_code, 503)

    def test_analysis_rejects_unallowlisted_supabase_user(self) -> None:
        with (
            patch.object(main, "OPENAI_API_KEY", "test-key"),
            patch.object(main, "OPENAI_MODEL", "test-model"),
            patch.object(main, "SUPABASE_URL", "https://supabase.example"),
            patch.object(main, "SUPABASE_PUBLISHABLE_KEY", "test-publishable-key"),
            patch.object(main, "AI_ALLOWED_EMAILS", {"allowed@example.com"}),
            patch.object(
                main,
                "verify_supabase_user",
                return_value={"id": "test-user", "email": "blocked@example.com"},
            ) as verify_user,
        ):
            with self.assertRaises(HTTPException) as error:
                main.require_ai_user("Bearer test-token")
        self.assertEqual(error.exception.status_code, 403)
        verify_user.assert_called_once_with("Bearer test-token")

    def test_analysis_sends_only_aggregates_and_returns_model_output(self) -> None:
        captured: dict[str, object] = {}

        class FakeResponses:
            def create(self, **kwargs: object) -> SimpleNamespace:
                captured.update(kwargs)
                return SimpleNamespace(output_text="Observed: 3 phone listings.")

        class FakeOpenAI:
            def __init__(self, **_: object) -> None:
                self.responses = FakeResponses()

        with (
            patch.object(main, "OPENAI_API_KEY", "test-key"),
            patch.object(main, "OPENAI_MODEL", "test-model"),
            patch.object(main, "OpenAI", FakeOpenAI),
            patch.object(main, "reserve_ai_usage") as reserve_usage,
        ):
            result = main.analyze_market(make_payload(), {"id": "test-user"})

        submitted = json.loads(str(captured["input"]))
        reserve_usage.assert_called_once_with("test-user")
        self.assertEqual(result["analysis"], "Observed: 3 phone listings.")
        self.assertEqual(result["model"], "test-model")
        self.assertFalse(captured["store"])
        self.assertEqual(submitted["listing_count"], 3)
        self.assertNotIn("title", submitted)
        self.assertNotIn("location", submitted)


if __name__ == "__main__":
    unittest.main()
