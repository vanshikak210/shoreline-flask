"""
Ethical public-page scraper for the Shoreline site (AP CSP "Ethical Web Scraping" assignment).

scrape_public_items(page_url, tag_name, css_class, delay_seconds) downloads ONE public page and
returns [{"title", "url"}, ...] for every matching tag that contains a link. It is polite on purpose:
  * it checks the site's robots.txt first and refuses pages the site asks bots not to fetch,
  * it sends a clear User-Agent that says who we are,
  * it times out after 10 seconds, stops on any HTTP error, and pauses after the request,
  * it keeps only http/https links (no mailto:, javascript:, etc.) and turns relative links into full URLs.
It never logs in, never touches paywalled or private pages, and collects only titles and public links.
"""

import time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

USER_AGENT = "ClassNonprofitScraper/1.0 (Educational Web Project)"
TIMEOUT_SECONDS = 10


class ScrapeNotAllowed(Exception):
    """The site's robots.txt asks bots not to fetch this page."""


def _is_http_url(url):
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def allowed_by_robots(page_url, user_agent=USER_AGENT):
    """True if the site's robots.txt lets us fetch page_url.

    No robots.txt (404/410) means everything is allowed. 401/403 means the site is shutting bots
    out, so we do not scrape. A server error raises, so we never guess about permission."""
    parsed = urlparse(page_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    response = requests.get(robots_url, headers={"User-Agent": user_agent}, timeout=TIMEOUT_SECONDS)
    if response.status_code in (404, 410):
        return True
    if response.status_code in (401, 403):
        return False
    response.raise_for_status()

    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser.can_fetch(user_agent, page_url)


def scrape_public_items(page_url, tag_name="h2", css_class=None, delay_seconds=1):
    if not _is_http_url(page_url):
        raise ValueError("page_url must be an http or https URL")
    if not allowed_by_robots(page_url):
        raise ScrapeNotAllowed(f"robots.txt asks bots not to fetch {page_url}")

    headers = {"User-Agent": USER_AGENT}

    response = requests.get(page_url, headers=headers, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    elements = (
        soup.find_all(tag_name, class_=css_class)
        if css_class
        else soup.find_all(tag_name)
    )

    items = []
    for el in elements:
        title = el.get_text(" ", strip=True)
        link_el = el.find("a")
        raw_href = link_el["href"].strip() if link_el and link_el.has_attr("href") else ""
        full_url = urljoin(page_url, raw_href) if raw_href else ""

        if title and full_url and _is_http_url(full_url):
            items.append({
                "title": title,
                "url": full_url,
            })

    if delay_seconds > 0:
        time.sleep(delay_seconds)

    return items
