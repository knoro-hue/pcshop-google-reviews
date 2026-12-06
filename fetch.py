#!/usr/bin/env python3
"""Google Places API (New) でPCショップ各店の★評価・口コミ件数を取得する。

usage:
  python fetch.py discover   # 店舗一覧 data/stores.csv を作成・更新
  python fetch.py collect    # data/reviews.csv に当日分を追記
"""
import csv
import datetime
import os
import pathlib
import sys
import time

import requests

API_KEY = os.environ["GOOGLE_MAPS_API_KEY"]
DATA = pathlib.Path("data")
STORES = DATA / "stores.csv"
REVIEWS = DATA / "reviews.csv"
JST = datetime.timezone(datetime.timedelta(hours=9))
# Place Details Enterprise SKU の無料枠(月1,000件)に余裕を残した上限
MONTHLY_LIMIT = int(os.environ.get("MONTHLY_LIMIT", "950"))

# チェーン名: 店舗名に含まれるべきキーワード（店舗判定用）
CHAINS = {
    "ドスパラ": ["ドスパラ", "dospara"],
    "パソコン工房": ["パソコン工房"],
    "アプライド": ["アプライド"],
    "ソフマップ": ["ソフマップ", "sofmap"],
    "ツクモ": ["ツクモ", "tsukumo"],
}

PREFS = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県",
    "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県", "新潟県", "富山県", "石川県", "福井県",
    "山梨県", "長野県", "岐阜県", "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府",
    "兵庫県", "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県",
    "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県",
    "鹿児島県", "沖縄県",
]


def request(method, url, field_mask, **kw):
    headers = {"X-Goog-Api-Key": API_KEY, "X-Goog-FieldMask": field_mask}
    for attempt in range(5):
        r = requests.request(method, url, headers=headers, timeout=30, **kw)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 503):
            time.sleep(2 ** attempt * 5)
            continue
        raise RuntimeError(f"{r.status_code} {r.text[:300]}")
    raise RuntimeError(f"retry exceeded: {url}")


def text_search(query):
    url = "https://places.googleapis.com/v1/places:searchText"
    mask = "places.id,places.displayName,places.formattedAddress,nextPageToken"
    body = {"textQuery": query, "languageCode": "ja", "regionCode": "JP", "pageSize": 20}
    while True:
        js = request("POST", url, mask, json=body)
        yield from js.get("places", [])
        token = js.get("nextPageToken")
        if not token:
            break
        body["pageToken"] = token
        time.sleep(2)


def is_store(name, addr, keywords):
    """店舗名がチェーン名で始まり、住所が国内の都道府県を含むものだけ店舗とみなす。"""
    n = name.strip().lower()
    if not any(n.startswith(k.lower()) for k in keywords):
        return False  # 例: 日本アプライドテクノロジ（別会社）を除外
    if "株式会社" in name:
        return False  # 本社・法人登録を除外
    return any(p in addr for p in PREFS)


def load_stores():
    if not STORES.exists():
        return {}
    with STORES.open(encoding="utf-8") as f:
        return {row["place_id"]: row for row in csv.DictReader(f)}


def discover():
    stores = load_stores()
    for chain, keywords in CHAINS.items():
        for pref in PREFS:
            for p in text_search(f"{chain} {pref}"):
                name = p.get("displayName", {}).get("text", "")
                addr = p.get("formattedAddress", "")
                if not is_store(name, addr, keywords):
                    continue
                if p["id"] not in stores:
                    stores[p["id"]] = {
                        "chain": chain, "place_id": p["id"], "name": name,
                        "address": addr, "active": "1",
                    }
                    print(f"NEW {chain}: {name}")
            time.sleep(1)
    DATA.mkdir(exist_ok=True)
    with STORES.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["chain", "place_id", "name", "address", "active"])
        w.writeheader()
        w.writerows(sorted(stores.values(), key=lambda r: (r["chain"], r["address"])))
    print(f"total {len(stores)} stores -> {STORES}")


def used_this_month(month):
    if not REVIEWS.exists():
        return 0
    with REVIEWS.open(encoding="utf-8") as f:
        return sum(1 for r in csv.DictReader(f) if r["date"].startswith(month))


def collect():
    stores = [s for s in load_stores().values() if s["active"] == "1"]
    if not stores:
        sys.exit("data/stores.csv がありません。先に discover を実行してください")
    today = datetime.datetime.now(JST).date().isoformat()
    if used_this_month(today) > 0:
        print(f"SKIP: {today} は取得済み")
        return
    used = used_this_month(today[:7])
    if used + len(stores) > MONTHLY_LIMIT:
        print(f"SKIP: 今月 {used} 件使用済み。{len(stores)} 件追加すると上限 {MONTHLY_LIMIT} を超える")
        return
    new_file = not REVIEWS.exists()
    DATA.mkdir(exist_ok=True)
    with REVIEWS.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["date", "chain", "place_id", "name", "rating", "user_rating_count"])
        for s in stores:
            rating, count, name = "", "", s["name"]
            try:
                js = request(
                    "GET", f"https://places.googleapis.com/v1/places/{s['place_id']}",
                    "id,displayName,rating,userRatingCount", params={"languageCode": "ja"},
                )
                rating = js.get("rating", "")
                count = js.get("userRatingCount", "")
                name = js.get("displayName", {}).get("text", name)
            except Exception as e:  # 1店舗の失敗で全体を止めない
                print(f"ERROR {s['name']}: {e}", file=sys.stderr)
            # 失敗分も課金対象になり得るため空欄行として記録し件数に含める
            w.writerow([today, s["chain"], s["place_id"], name, rating, count])
            time.sleep(1)
    print(f"collected {len(stores)} stores for {today} (今月累計 {used + len(stores)})")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("discover", "collect"):
        sys.exit(__doc__)
    {"discover": discover, "collect": collect}[sys.argv[1]]()
