from datetime import datetime

from __init__ import db


class ResourceItem(db.Model):
    """A public item (title + link) collected by api/scraper.py. url is unique, so the same
    link is never saved twice."""

    __tablename__ = "resource_items"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(500), nullable=False)
    url = db.Column(db.String(1000), unique=True, nullable=False)
    scraped_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {"id": self.id, "title": self.title, "url": self.url}
