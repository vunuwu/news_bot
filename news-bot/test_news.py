import sqlite3
import unittest
from unittest.mock import patch

import app


class NewsTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE seen(id TEXT PRIMARY KEY)")
        self.db.execute("CREATE TABLE state(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.items = [
            {"id": "new", "title": "Новая новость Fortnite", "url": "https://example.com/new"},
            {"id": "old", "title": "Старая новость Fortnite", "url": "https://example.com/old"},
        ]

    def tearDown(self):
        self.db.close()

    @patch("app.send_news")
    @patch("app.fetch_feed")
    def test_initial_send_and_no_duplicates(self, fetch, send):
        fetch.return_value = self.items
        self.assertEqual(app.check_once(self.db, "token", "chat", "feed"), 1)
        self.assertEqual(app.check_once(self.db, "token", "chat", "feed"), 0)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.args[2]["id"], "new")

    @patch("app.send_news", side_effect=[RuntimeError("failed"), None])
    @patch("app.fetch_feed")
    def test_failed_send_is_retried(self, fetch, send):
        fetch.return_value = self.items
        with self.assertRaises(RuntimeError):
            app.check_once(self.db, "token", "chat", "feed")
        self.assertEqual(app.check_once(self.db, "token", "chat", "feed"), 1)
        self.assertEqual(send.call_count, 2)


if __name__ == "__main__":
    unittest.main()
