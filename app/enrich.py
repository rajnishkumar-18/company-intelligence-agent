import urllib.parse
import xml.etree.ElementTree as ET

import httpx
from playwright.sync_api import sync_playwright


def scrape_website_playwright(url: str) -> dict:
    """Signal 1: Real headless Chromium browser automation on public website."""
    if not url:
        return {
            "source_type": "website_playwright",
            "source_url": "",
            "success": False,
            "payload": {},
            "error": "No website URL provided",
        }
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            page = browser.new_page()
            page.goto(url, timeout=15000, wait_until="domcontentloaded")
            title = page.title()
            body_text = page.evaluate("() => document.body ? document.body.innerText : ''")
            links = page.evaluate("""
                () => Array.from(document.querySelectorAll('a'))
                      .map(a => a.innerText.trim().toLowerCase())
                      .filter(t => ['careers', 'jobs', 'pricing', 'about', 'docs', 'api'].includes(t))
            """)
            browser.close()

        return {
            "source_type": "website_playwright",
            "source_url": url,
            "success": True,
            "payload": {
                "title": title,
                "key_sections_found": list(set(links)),
                "text_snippet": " ".join(body_text.split())[:2500],
            },
            "error": None,
        }
    except Exception as e:
        return {
            "source_type": "website_playwright",
            "source_url": url,
            "success": False,
            "payload": {},
            "error": str(e)[:300],
        }


def fetch_google_news(company_name: str) -> dict:
    """Signal 2: Recent public news headlines from Google News RSS."""
    q = urllib.parse.quote(company_name)
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    try:
        resp = httpx.get(url, timeout=10.0, follow_redirects=True)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        headlines = []
        for item in root.findall(".//item")[:5]:
            headlines.append({
                "title": item.findtext("title", ""),
                "pubDate": item.findtext("pubDate", ""),
            })
        return {
            "source_type": "google_news_rss",
            "source_url": url,
            "success": len(headlines) > 0,
            "payload": {"headlines": headlines},
            "error": None if headlines else "No news articles found",
        }
    except Exception as e:
        return {
            "source_type": "google_news_rss",
            "source_url": url,
            "success": False,
            "payload": {},
            "error": str(e)[:300],
        }


def fetch_github_signal(company_name: str) -> dict:
    """Signal 3: Public GitHub engineering activity."""
    q = urllib.parse.quote(company_name)
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page=3"
    try:
        resp = httpx.get(
            url,
            timeout=10.0,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "lh2-agent"},
        )
        resp.raise_for_status()
        data = resp.json()
        repos = [
            {"name": r["full_name"], "stars": r["stargazers_count"], "desc": r.get("description")}
            for r in data.get("items", [])[:3]
        ]
        return {
            "source_type": "github_public_api",
            "source_url": url,
            "success": True,
            "payload": {"total_count": data.get("total_count", 0), "top_repos": repos},
            "error": None,
        }
    except Exception as e:
        return {
            "source_type": "github_public_api",
            "source_url": url,
            "success": False,
            "payload": {},
            "error": str(e)[:300],
        }


def enrich_company(name: str, website: str) -> list[dict]:
    return [
        scrape_website_playwright(website),
        fetch_google_news(name),
        fetch_github_signal(name),
    ]