"""Чтение новостей из RSS/Atom; отправка в Telegram здесь не выполняется."""
import html
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse

import requests

MEDIA = "{http://search.yahoo.com/mrss/}"
ATOM = "{http://www.w3.org/2005/Atom}"


def text_only(value):
    value = re.sub(r"<[^>]*>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def safe_url(base, value):
    url = urljoin(base, value or "")
    return url if value and urlparse(url).scheme in ("https", "http") else ""


def parse_feed(content, feed_url):
    root = ET.fromstring(content)
    items = root.findall("./channel/item") or root.findall(ATOM + "entry")
    results = []
    for item in items:
        atom = item.tag == ATOM + "entry"
        prefix = ATOM if atom else ""
        title = text_only(item.findtext(prefix + "title"))
        description = text_only(item.findtext(prefix + "summary") if atom else item.findtext("description"))
        if atom:
            links = item.findall(ATOM + "link")
            link = next((x.get("href") for x in links if x.get("rel", "alternate") == "alternate"), "")
            identifier = item.findtext(ATOM + "id")
        else:
            link = item.findtext("link")
            identifier = item.findtext("guid")
        link = safe_url(feed_url, link)
        identifier = (identifier or link or "").strip()
        if not title or not link or not identifier:
            continue
        picture = ""
        for element in list(item.findall(MEDIA + "content")) + list(item.findall(MEDIA + "thumbnail")) + list(item.findall("enclosure")):
            content_type = element.get("type", "")
            if element.tag.endswith("thumbnail") or element.get("medium") == "image" or content_type.startswith("image/"):
                picture = safe_url(feed_url, element.get("url"))
                if picture:
                    break
        results.append({"id": identifier, "title": title, "description": description, "url": link, "image": picture})
    return results


def fetch_feed(url):
    response = requests.get(url, timeout=20, headers={"User-Agent": "HonestiNewsBot/1.0"})
    response.raise_for_status()
    if len(response.content) > 5_000_000:
        raise ValueError("Новостная лента слишком большая")
    return parse_feed(response.content, response.url)
