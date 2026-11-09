"""Google Maps 抓取：读取 queries.txt，调用 Apify 的 Google Maps Scraper，输出 leads_raw.csv

用法：
    export APIFY_TOKEN=你的token
    python apify_maps.py queries.txt leads_raw.csv --max 50

queries.txt 每行一条：搜索词 | 城市, 国家
    restaurant equipment supplier | Munich, Germany
"""
import argparse
import csv
import json
import os
import sys
import urllib.request

ACTOR = "compass~crawler-google-places"  # Apify 上的 Google Maps Scraper
API = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items?token={token}&timeout=600"

FIELDS = ["query", "name", "category", "website", "phone", "address", "city",
          "country_code", "rating", "reviews", "maps_url"]


def read_queries(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "|" in line:
                term, loc = [x.strip() for x in line.split("|", 1)]
            else:
                term, loc = line, ""
            out.append((term, loc))
    return out


def run_actor(token, term, loc, max_items):
    payload = {
        "searchStringsArray": [term],
        "locationQuery": loc,
        "maxCrawledPlacesPerSearch": max_items,
        "language": "en",
        "skipClosedPlaces": True,
    }
    req = urllib.request.Request(
        API.format(actor=ACTOR, token=token),
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=660) as r:
        return json.loads(r.read().decode())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("queries")
    ap.add_argument("output")
    ap.add_argument("--max", type=int, default=50, help="每个抓取词最多抓多少家")
    a = ap.parse_args()

    token = os.environ.get("APIFY_TOKEN")
    if not token:
        sys.exit("缺少 APIFY_TOKEN。请先 export APIFY_TOKEN=你的token，或改用 Apify 网页端手动抓取后导出 CSV。")

    rows = []
    for term, loc in read_queries(a.queries):
        print(f"抓取：{term} @ {loc}", file=sys.stderr)
        try:
            items = run_actor(token, term, loc, a.max)
        except Exception as e:  # 单条失败不影响其他抓取词
            print(f"  失败：{e}", file=sys.stderr)
            continue
        for it in items:
            rows.append({
                "query": f"{term} | {loc}",
                "name": it.get("title", ""),
                "category": it.get("categoryName", ""),
                "website": it.get("website", "") or "",
                "phone": it.get("phone", "") or "",
                "address": it.get("address", "") or "",
                "city": it.get("city", "") or "",
                "country_code": it.get("countryCode", "") or "",
                "rating": it.get("totalScore", "") or "",
                "reviews": it.get("reviewsCount", "") or "",
                "maps_url": it.get("url", "") or "",
            })
        print(f"  得到 {len(items)} 条", file=sys.stderr)

    with open(a.output, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"完成：共 {len(rows)} 条 → {a.output}")


if __name__ == "__main__":
    main()
