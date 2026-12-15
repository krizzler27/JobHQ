"""Unit tests for read-only Playbook Markdown loader and router."""

import unittest

from backend.api.routers.playbook import list_playbook_articles
from backend.services.playbook import PlaybookService, load_default_playbook_articles


class PlaybookServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = PlaybookService()

    def test_loads_five_markdown_guides(self) -> None:
        articles = load_default_playbook_articles()
        self.assertEqual(len(articles), 5)
        slugs = {a["slug"] for a in articles}
        self.assertIn("profile-calibration", slugs)
        self.assertIn("linkedin-email-alerts", slugs)
        self.assertIn("theirstack-setup-quotas", slugs)
        self.assertIn("theirstack-smart-filters", slugs)
        self.assertIn("daily-jobhq-routine", slugs)

    def test_filtering_and_lookup(self) -> None:
        ts_articles = self.service.list_articles(category="Job Search")
        self.assertEqual(len(ts_articles), 2)

        searched = self.service.list_articles(search="350 free credits")
        self.assertEqual(len(searched), 1)
        self.assertEqual(searched[0]["slug"], "theirstack-setup-quotas")

        single = self.service.get_article("daily-jobhq-routine")
        self.assertIsNotNone(single)
        assert single is not None
        self.assertEqual(single["action_tab"], "overview")

    def test_router_list_endpoint(self) -> None:
        payload = list_playbook_articles(category="Job Alerts", search=None)
        self.assertEqual(len(payload["articles"]), 1)
        self.assertEqual(payload["articles"][0]["slug"], "linkedin-email-alerts")


if __name__ == "__main__":
    unittest.main()
