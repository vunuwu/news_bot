"""Тестовый новостной бот: RSS → личный Telegram-чат администратора."""
import logging
import os
import sqlite3
import time
import argparse
from html import escape
from pathlib import Path

import requests

from feed_parser import fetch_feed

DEFAULT_FEED = "https://news.google.com/rss/search?q=Fortnite%20when%3A2d&hl=ru&gl=RU&ceid=RU%3Aru"
log = logging.getLogger("news_bot")


def is_russian(text):
    letters = [char for char in text if char.isalpha()]
    cyrillic = sum("а" <= c.lower() <= "я" or c.lower() == "ё" for c in letters)
    return bool(letters) and cyrillic >= 4 and cyrillic / len(letters) >= 0.3


def message_for(item):
    # Не копируем полный текст чужой статьи; даём заголовок и ссылку на источник.
    title = escape(item["title"][:300])
    url = escape(item["url"], quote=True)
    return f"📰 <b>{title}</b>\n\n<a href=\"{url}\">Читать новость</a>"


def send_news(token, chat_id, item):
    base = f"https://api.telegram.org/bot{token}/"
    text = message_for(item)
    if item.get("image"):
        try:
            response = requests.post(base + "sendPhoto", json={"chat_id": chat_id, "photo": item["image"], "caption": text, "parse_mode": "HTML"}, timeout=30)
            if response.ok and response.json().get("ok"):
                return
            log.warning("Фото недоступно Telegram, отправляем текст")
        except (requests.RequestException, ValueError):
            # Сетевой сбой может произойти уже после приёма фото Telegram.
            # Повтор на следующем цикле вместо немедленной отправки второго сообщения.
            raise
    response = requests.post(base + "sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=30)
    response.raise_for_status()
    if not response.json().get("ok"):
        raise RuntimeError("Telegram не принял сообщение; проверьте ID чата и права бота")


def check_once(db, token, chat_id, feed_url):
    items = [item for item in fetch_feed(feed_url) if is_russian(item["title"])]
    if not items:
        return 0
    initialized = db.execute("SELECT 1 FROM state WHERE key='initialized'").fetchone()
    if not initialized:
        # Первую свежую новость отправляем для проверки, прежние не рассылаем.
        for item in items[1:]:
            db.execute("INSERT OR IGNORE INTO seen(id) VALUES (?)", (item["id"],))
        db.execute("INSERT INTO state(key,value) VALUES ('initialized','1')")
        db.commit()
        items = items[:1]
    sent = 0
    for item in reversed(items):
        if db.execute("SELECT 1 FROM seen WHERE id=?", (item["id"],)).fetchone():
            continue
        send_news(token, chat_id, item)
        db.execute("INSERT OR IGNORE INTO seen(id) VALUES (?)", (item["id"],))
        db.commit()
        sent += 1
    return sent


def main():
    parser = argparse.ArgumentParser(description="Новости Fortnite в Telegram")
    parser.add_argument("--once", action="store_true", help="проверить ленту один раз и завершиться")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = os.environ.get("NEWS_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("NEWS_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise SystemExit("Задайте NEWS_BOT_TOKEN и NEWS_CHAT_ID; сначала откройте бота и нажмите /start.")
    feed_url = os.environ.get("NEWS_FEED_URL", DEFAULT_FEED).strip()
    interval = max(60, int(os.environ.get("NEWS_INTERVAL", "300")))
    data_dir = Path(os.environ.get("NEWS_DATA_DIR", str(Path.home() / ".honesti-news"))).expanduser()
    data_dir.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(data_dir / "news.db") as db:
        db.execute("CREATE TABLE IF NOT EXISTS seen(id TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.commit()
        while True:
            try:
                count = check_once(db, token, chat_id, feed_url)
                if count:
                    log.info("Отправлено новостей: %s", count)
            except Exception as exc:
                # Ошибки HTTP-клиента иногда содержат URL с токеном.
                log.error("Не удалось получить или отправить новости (%s)", type(exc).__name__)
                if args.once:
                    raise SystemExit(1) from None
            if args.once:
                break
            time.sleep(interval)


if __name__ == "__main__":
    main()
