#!/usr/bin/env python3
"""Tests for Ugly Sweater Setu. Run: python3 -m unittest test_agent -v"""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

import agent

TODAY = date(2026, 12, 30)


class ParseTests(unittest.TestCase):
    def test_indian_date_formats(self):
        self.assertEqual(agent.find_dates("last date 4 January 2027"), [date(2027, 1, 4)])
        self.assertEqual(agent.find_dates("by 11/01/2027"), [date(2027, 1, 11)])  # day-first
        self.assertEqual(agent.find_dates("before January 19, 2027"), [date(2027, 1, 19)])
        self.assertEqual(agent.find_dates("deadline 2027-01-02"), [date(2027, 1, 2)])

    def test_money(self):
        money = agent.find_money("Prize $2,500 and 1000 USDC, fee Rs 500")
        self.assertIn("$2,500", money)
        self.assertTrue(any("USDC" in m for m in money))

    def test_card_extraction(self):
        card = agent.parse_notice(
            "Big Hackathon\nOpen to B.Tech students in India. Prize pool $1,000. "
            "Register your team and submit the deck before 4 January 2027.",
            today=TODAY)
        self.assertEqual(card["deadline"], "2027-01-04")
        self.assertEqual(card["days_left"], 5)
        self.assertEqual(card["urgency"], "soon")
        self.assertTrue(card["eligibility"])
        self.assertTrue(card["actions"])
        self.assertIn("5 din bache", card["plain"])

    def test_no_date_is_honest(self):
        card = agent.parse_notice("Some notice with no date at all here.", today=TODAY)
        self.assertIsNone(card["deadline"])
        self.assertEqual(card["urgency"], "no-date")


class StoreTests(unittest.TestCase):
    def test_persist_dedupe_and_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            store = agent.Store(path)
            later = agent.parse_notice("Later thing\nSubmit by 19 January 2027 please now.", today=TODAY)
            sooner = agent.parse_notice("Sooner thing\nSubmit by 2 January 2027 please now.", today=TODAY)
            store.add(later)
            store.add(sooner)
            store.add(dict(sooner))  # duplicate title+deadline is ignored
            self.assertEqual(len(store.cards), 2)
            reloaded = agent.Store(path)  # survives restart, like on a Sprite
            ordered = reloaded.sorted_cards(today=TODAY)
            self.assertEqual(ordered[0]["title"], "Sooner thing")
            self.assertIn("Sooner thing", agent.briefing(ordered))
            self.assertTrue(reloaded.mark_done(ordered[0]["id"]))


class ConnectorTests(unittest.TestCase):
    def test_gateway_env_override(self):
        os.environ["GITHUB_GATEWAY_BASE_URL"] = "http://sprite.internal/v1/gateway/github/conn_x/"
        try:
            self.assertEqual(agent.discover_gateway("github"),
                             "http://sprite.internal/v1/gateway/github/conn_x")
        finally:
            del os.environ["GITHUB_GATEWAY_BASE_URL"]

    def test_issues_become_cards_and_prs_skipped(self):
        seen = {}

        def fake_fetch(url):
            seen["url"] = url
            return [
                {"title": "Bounty: docs example $100",
                 "body": "Submit a PR before 4 January 2027. Open to students.",
                 "html_url": "https://github.com/a/b/issues/1"},
                {"title": "A pull request", "body": "", "pull_request": {},
                 "html_url": "https://github.com/a/b/pull/2"},
            ]

        cards, via = agent.fetch_github_issues(
            "a/b", gateway="http://sprite.internal/v1/gateway/github/conn_x",
            fetcher=fake_fetch)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["deadline"], "2027-01-04")
        self.assertIn("/repos/a/b/issues", seen["url"])
        self.assertIn("connector", via)

    def test_bad_repo_rejected(self):
        with self.assertRaises(ValueError):
            agent.fetch_github_issues("not a repo", gateway="http://x", fetcher=lambda u: [])


class PageTests(unittest.TestCase):
    def test_accessibility_hooks_present(self):
        for needle in ("aria-live", "prefers-reduced-motion", "speechSynthesis",
                       "focus-visible", "Large text", "High contrast"):
            self.assertIn(needle, agent.PAGE)


if __name__ == "__main__":
    unittest.main()
