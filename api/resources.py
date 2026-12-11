"""
Scraped public resources for the Shoreline site (AP CSP "Ethical Web Scraping" assignment).

Routes:
    POST /api/resources/sync   (Admin only) run the scraper and save NEW items, no duplicates
    GET  /api/resources        public JSON list of the saved items (the frontend reads this)
    GET  /resources            the saved items as an HTML page (templates/resources.html)

What gets scraped is set by environment variables, so nothing is hard-coded:
    RESOURCE_SCRAPE_URL   default https://shorelinecs.org/blog-news-media/  (Shoreline's own public news page)
    RESOURCE_SCRAPE_TAG   default h3     (each news title is an h3 that wraps a link)
    RESOURCE_SCRAPE_CLASS default none   (set it if the page's titles share a CSS class)
"""

import os
import time

from flask import Blueprint, jsonify, render_template
from requests import RequestException
from sqlalchemy.exc import IntegrityError, OperationalError

from __init__ import db
from api.authorize import token_required
from api.scraper import ScrapeNotAllowed, scrape_public_items
from model.resource import ResourceItem

resources_bp = Blueprint("resources_bp", __name__)

MIN_SECONDS_BETWEEN_SYNCS = 60
_last_sync = {"at": 0.0}


def ensure_resource_table():
    """Create the table if missing (safe to call on every request, like the other Shoreline tables)."""
    try:
        ResourceItem.__table__.create(bind=db.engine, checkfirst=True)
    except OperationalError:
        db.session.rollback()  # another gunicorn worker created it first


def save_unique_items(scraped_items):
    """Save items whose url is not stored yet. Returns how many NEW rows were added."""
    added_count = 0
    seen = set()
    for item in scraped_items:
        if item["url"] in seen:  # the same link twice on one page
            continue
        seen.add(item["url"])
        existing = ResourceItem.query.filter_by(url=item["url"]).first()
        if not existing:
            db.session.add(ResourceItem(title=item["title"][:500], url=item["url"][:1000]))
            added_count += 1

    try:
        db.session.commit()
    except IntegrityError:  # another request saved the same url a moment ago
        db.session.rollback()
        return 0
    return added_count


@resources_bp.route("/api/resources/sync", methods=["POST"])
@token_required("Admin")
def sync_resources():
    ensure_resource_table()
    wait = MIN_SECONDS_BETWEEN_SYNCS - (time.time() - _last_sync["at"])
    if wait > 0:
        return jsonify({"message": f"Synced recently. Try again in {int(wait) + 1} seconds."}), 429
    _last_sync["at"] = time.time()

    target_url = os.environ.get("RESOURCE_SCRAPE_URL", "https://shorelinecs.org/blog-news-media/")
    try:
        scraped = scrape_public_items(
            target_url,
            tag_name=os.environ.get("RESOURCE_SCRAPE_TAG", "h3"),
            css_class=os.environ.get("RESOURCE_SCRAPE_CLASS") or None,
            delay_seconds=1,
        )
    except ScrapeNotAllowed as error:
        return jsonify({"message": str(error)}), 403
    except (RequestException, ValueError) as error:
        return jsonify({"message": f"Could not read the page: {error}"}), 502

    added = save_unique_items(scraped)
    return jsonify({
        "scraped_count": len(scraped),
        "new_saved_count": added,
    }), 200


@resources_bp.route("/api/resources")
def resources_json():
    ensure_resource_table()
    items = ResourceItem.query.order_by(ResourceItem.id.asc()).all()
    return jsonify({"items": [item.to_dict() for item in items]})


@resources_bp.route("/resources")
def list_resources():
    ensure_resource_table()
    items = ResourceItem.query.order_by(ResourceItem.id.asc()).all()
    return render_template("resources.html", items=items)
