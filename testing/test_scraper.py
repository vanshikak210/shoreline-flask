"""Tests for api/scraper.py and api/resources.py using a fake local "nonprofit site" (no internet).

Run from the repo root:  python -m unittest testing.test_scraper -v
"""
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

PAGE = """<html><body>
<h3 class="post"><a href="/news/free-clinic">Free Clinic</a></h3>
<h3 class="post"><a href="https://example.org/news/food-drive">Food Drive</a></h3>
<h3 class="post"><a href="mailto:hi@example.org">Email us</a></h3>
<h3 class="post"><a href="javascript:alert(1)">Bad link</a></h3>
<h3 class="post">No link here</h3>
<h3 class="post"><a href="/news/free-clinic">Free Clinic</a></h3>
<h3 class="other"><a href="/news/other">Other class</a></h3>
</body></html>"""

ROBOTS = {"allow": "User-agent: *\nDisallow: /private/\n", "block": "User-agent: *\nDisallow: /\n"}
state = {"robots": "allow"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/robots.txt":
            body, code = ROBOTS[state["robots"]], 200
        elif self.path == "/events":
            body, code = PAGE, 200
        else:
            body, code = "nope", 404
        self.send_response(code)
        self.send_header("Content-Type", "text/html" if self.path != "/robots.txt" else "text/plain")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


class ScraperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        state["robots"] = "allow"

    def test_finds_titles_and_full_urls(self):
        from api.scraper import scrape_public_items
        items = scrape_public_items(self.base + "/events", "h3", "post", delay_seconds=0)
        urls = [i["url"] for i in items]
        self.assertIn(self.base + "/news/free-clinic", urls)   # relative link became a full URL
        self.assertIn("https://example.org/news/food-drive", urls)
        self.assertEqual(len(items), 3)                          # mailto, javascript and no-link skipped; other class skipped
        self.assertTrue(all(u.startswith(("http://", "https://")) for u in urls))

    def test_class_is_optional(self):
        from api.scraper import scrape_public_items
        items = scrape_public_items(self.base + "/events", "h3", delay_seconds=0)
        self.assertEqual(len(items), 4)                          # now includes the "other" class

    def test_robots_block_is_respected(self):
        from api.scraper import ScrapeNotAllowed, scrape_public_items
        state["robots"] = "block"
        with self.assertRaises(ScrapeNotAllowed):
            scrape_public_items(self.base + "/events", "h3", delay_seconds=0)

    def test_http_error_stops(self):
        import requests
        from api.scraper import scrape_public_items
        with self.assertRaises(requests.HTTPError):
            scrape_public_items(self.base + "/missing", "h3", delay_seconds=0)

    def test_rejects_non_http_page_url(self):
        from api.scraper import scrape_public_items
        with self.assertRaises(ValueError):
            scrape_public_items("file:///etc/passwd", "h3", delay_seconds=0)


class SaveUniqueTests(unittest.TestCase):
    def test_second_save_adds_nothing(self):
        import importlib, pkgutil
        import model
        for module in pkgutil.iter_modules(model.__path__):  # the User model links to the other models
            try:
                importlib.import_module(f"model.{module.name}")
            except Exception:
                pass
        from __init__ import app, db
        from api.resources import ensure_resource_table, save_unique_items
        from model.resource import ResourceItem
        items = [
            {"title": "Free Clinic", "url": "https://example.org/a"},
            {"title": "Food Drive", "url": "https://example.org/b"},
            {"title": "Free Clinic again", "url": "https://example.org/a"},  # same link twice on the page
        ]
        with app.app_context():
            ensure_resource_table()
            ResourceItem.query.filter(ResourceItem.url.like("https://example.org/%")).delete(synchronize_session=False)
            db.session.commit()
            self.assertEqual(save_unique_items(items), 2)
            self.assertEqual(save_unique_items(items), 0)   # the assignment's "second sync is 0" check
            self.assertEqual(ResourceItem.query.filter(ResourceItem.url.like("https://example.org/%")).count(), 2)
            ResourceItem.query.filter(ResourceItem.url.like("https://example.org/%")).delete(synchronize_session=False)
            db.session.commit()


if __name__ == "__main__":
    unittest.main()
