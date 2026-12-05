import json
import os
import random
import re
import time

import requests
from bs4 import BeautifulSoup

# ================== НАСТРОЙКИ ==================

BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬ_СЮДА_ТОКЕН")
CHAT_ID = os.getenv("CHAT_ID", "ВСТАВЬ_СЮДА_CHAT_ID")

# Мобильные телефоны, бренд Apple, вся Армения
SEARCH_URLS = [
    "https://www.list.am/ru/category/11?n=0&bid=327&crc=0",
]

# Только объявления, где в названии есть эти слова
KEYWORDS = ["iphone", "айфон", "apple", "այֆոն"]

CHECK_INTERVAL = 180
SEEN_FILE = "seen.json"
RUN_ONCE = os.getenv("RUN_ONCE") == "1"

# ===============================================

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "ru,en;q=0.9",
}

ITEM_RE = re.compile(r"/(?:[a-z]{2}/)?item/(\d+)")
PRICE_RE = re.compile(r"[\d\s.,]+\s*(?:֏|\$|€|₽|руб|драм)", re.IGNORECASE)


def load_seen():
    if not os.path.exists(SEEN_FILE):
        return None
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_seen(seen):
    data = sorted(seen, key=int)[-5000:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def fetch_items(url):
    r = requests.get(url, headers=HEADERS, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"list.am ответил кодом {r.status_code}")
    soup = BeautifulSoup(r.text, "html.parser")
    items = {}
    for a in soup.find_all("a", href=True):
        m = ITEM_RE.search(a["href"])
        if not m:
            continue
        item_id = m.group(1)
        if item_id in items:
            continue
        price_el = a.select_one(".p")
        title_el = a.select_one(".l")
        text = a.get_text(" ", strip=True)
        title = title_el.get_text(" ", strip=True) if title_el else text
        if price_el:
            price = price_el.get_text(" ", strip=True)
        else:
            pm = PRICE_RE.search(text)
            price = pm.group(0).strip() if pm else ""
        if not title:
            continue
        items[item_id] = {
            "id": item_id,
            "title": title[:200],
            "price": price,
            "link": f"https://www.list.am/ru/item/{item_id}",
        }
    return list(items.values())


def matches(item):
    if not KEYWORDS:
        return True
    t = item["title"].lower()
    return any(k.lower() in t for k in KEYWORDS)


def send_telegram(text):
    r = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text},
        timeout=20,
    )
    if not r.ok:
        print("Ошибка Telegram:", r.text)


def check(seen, notify=True):
    new_count = 0
    for url in SEARCH_URLS:
        try:
            items = fetch_items(url)
        except Exception as e:
            print("Не удалось загрузить", url, "-", e)
            continue
        print("Найдено на странице:", len(items))
        for item in items:
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            if notify and matches(item):
                msg = f"📱 {item['title']}"
                if item["price"]:
                    msg += f"\n💰 {item['price']}"
                msg += f"\n🔗 {item['link']}"
                send_telegram(msg)
                new_count += 1
                time.sleep(1)
    return new_count


def main():
    seen = load_seen()
    if seen is None:
        seen = set()
        check(seen, notify=False)
        save_seen(seen)
        send_telegram(f"✅ Бот запущен. Слежу за айфонами на list.am, сейчас на странице {len(seen)} объявлений.")
        print("Первый запуск, запомнил", len(seen), "объявлений")
        if RUN_ONCE:
            return
    if RUN_ONCE:
        n = check(seen)
        save_seen(seen)
        print("Новых:", n)
        return
    while True:
        n = check(seen)
        save_seen(seen)
        print(time.strftime("%H:%M:%S"), "— новых:", n)
        time.sleep(CHECK_INTERVAL + random.randint(0, 60))


if __name__ == "__main__":
    main()
