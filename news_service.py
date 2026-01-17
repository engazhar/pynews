# news_service.py
import os
import requests
import feedparser
from datetime import datetime
from dateutil import parser as date_parser

GNEWS_API_KEY = os.getenv("GNEWS_API_KEY")

# --- Language-specific RSS feeds ---
ENGLISH_RSS_FEEDS = [
    "http://feeds.bbci.co.uk/news/rss.xml",
    "http://feeds.reuters.com/reuters/topNews",
    "https://www.aljazeera.com/xml/rss/all.xml"
]

URDU_RSS_FEEDS = [
    "https://jang.com.pk/feed/",
    "https://www.express.pk/feed/urdu/",
    "https://www.nawaiwaqt.com.pk/feed/",
    "https://www.samaa.tv/urdu/feed/",
    "https://www.bbc.com/urdu/index.xml",
    "https://www.voanews.com/api/zq?z=3065",
    "https://www.dunyanews.tv/urdu/rss",
    "https://arynews.tv/urdu/feed/",
    "https://www.thenews.com.pk/urdu/rss",
    "https://www.geo.tv/rss/1/1"
]

MAX_ARTICLES = 20


def is_date_valid(date_str):
    """Check if string is a valid YYYY-MM-DD date"""
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def parse_date_fuzzy(date_str):
    """Safely parse various date formats"""
    if not date_str:
        return None
    try:
        if "T" in date_str:
            return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        if isinstance(date_str, tuple):
            return datetime(*date_str[:6])
        return date_parser.parse(date_str)
    except Exception:
        return None


def fetch_gnews_articles(lang="en", country="", from_date=None, query=""):
    if not GNEWS_API_KEY:
        return []

    # Only allow 'en' or 'ur'
    if lang not in ("en", "ur"):
        return []

    # Map Urdu to Pakistan for GNews
    if lang == "ur":
        lang = "ur"
        country = "pk"

    url = "https://gnews.io/api/v4/search" if query else "https://gnews.io/api/v4/top-headlines"
    params = {
        "token": GNEWS_API_KEY,
        "lang": lang,
        "max": MAX_ARTICLES * 2
    }
    if query:
        params["q"] = query
    if country:
        params["country"] = country
    if from_date:
        params["from"] = from_date

    try:
        res = requests.get(url, params=params, timeout=10)
        data = res.json()
        articles = []
        for item in data.get("articles", []):
            articles.append({
                "title": item["title"],
                "description": item.get("description", ""),
                "url": item["url"],
                "source": item["source"]["name"],
                "published_at": item.get("publishedAt", ""),
                "type": "gnews",
                "language": "ur" if lang == "ur" else "en"
            })
            if len(articles) >= MAX_ARTICLES:
                break
        return articles
    except Exception as e:
        print(f"GNews error: {e}")
        return []


def fetch_rss_articles(lang="en", from_date=None):
    if lang == "ur":
        feeds = URDU_RSS_FEEDS
    elif lang == "en":
        feeds = ENGLISH_RSS_FEEDS
    else:
        return []

    articles = []
    target_date = None
    if from_date:
        try:
            target_date = datetime.strptime(from_date, "%Y-%m-%d").date()
        except ValueError:
            pass

    for url in feeds:
        try:
            feed = feedparser.parse(url.strip())
            source = feed.feed.get("title", url)
            for entry in feed.entries:
                pub_dt = None
                if hasattr(entry, 'published_parsed') and entry.published_parsed:
                    pub_dt = datetime(*entry.published_parsed[:6])
                elif entry.get('published'):
                    pub_dt = parse_date_fuzzy(entry.published)

                if from_date and pub_dt:
                    if pub_dt.date() < target_date:
                        continue

                pub_iso = pub_dt.isoformat() if pub_dt else ""
                articles.append({
                    "title": entry.title,
                    "description": getattr(entry, 'summary', ''),
                    "url": entry.link,
                    "source": source,
                    "published_at": pub_iso,
                    "type": "rss",
                    "language": lang
                })
                if len(articles) >= MAX_ARTICLES * 2:
                    break
        except Exception as e:
            print(f"RSS error ({url}): {e}")
            continue

    return articles[:MAX_ARTICLES * 2]


def get_news_by_language(lang="en", query="", from_date=None):
    """
    Fetch news only in the specified language ('en' or 'ur').
    Returns combined GNews + RSS articles in that language.
    """
    if lang not in ("en", "ur"):
        return []

    # Determine country for GNews (only for Urdu → Pakistan)
    country = "pk" if lang == "ur" else ""

    gnews = fetch_gnews_articles(lang=lang, country=country, from_date=from_date, query=query)
    rss = fetch_rss_articles(lang=lang, from_date=from_date)

    combined = gnews + rss

    # Sort by published date (newest first)
    def sort_key(item):
        dt_str = item.get("published_at") or ""
        try:
            return datetime.fromisoformat(dt_str.replace("Z", "+00:00")) if dt_str else datetime.min
        except ValueError:
            return datetime.min

    combined.sort(key=sort_key, reverse=True)
    return combined[:MAX_ARTICLES * 3]