"""抓取公开帖子下的评论者：posts.txt → engagers.csv

用法：
    export APIFY_TOKEN=你的token
    python apify_engagers.py posts.txt engagers.csv --platform instagram --max 200
    python apify_engagers.py posts.txt engagers.csv --actor 作者~actor名 --input-json '{"自定义":"参数"}'

内置平台（Actor 名称与参数以 Apify 页面为准，变更时用 --actor 覆盖）：
    instagram  apify~instagram-comment-scraper   参数 directUrls, resultsLimit
    facebook   apify~facebook-comments-scraper   参数 startUrls, resultsLimit
    youtube    streamers~youtube-comments-scraper 参数 startUrls, maxComments
输出字段：platform, post_url, username, profile_url, comment, likes, timestamp
"""
import argparse
import csv
import json
import os
import sys
import urllib.request

API = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items?token={token}&timeout=600"

PRESETS = {
    "instagram": {
        "actor": "apify~instagram-comment-scraper",
        "input": lambda urls, n: {"directUrls": urls, "resultsLimit": n},
    },
    "facebook": {
        "actor": "apify~facebook-comments-scraper",
        "input": lambda urls, n: {"startUrls": [{"url": u} for u in urls], "resultsLimit": n},
    },
    "youtube": {
        "actor": "streamers~youtube-comments-scraper",
        "input": lambda urls, n: {"startUrls": [{"url": u} for u in urls], "maxComments": n},
    },
}


def first(d, *keys):
    """不同 Actor 的字段名不一样，按顺序取第一个有值的字段"""
    for k in keys:
        cur = d
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if cur not in (None, ""):
            return cur
    return ""


def normalize(platform, it):
    username = first(it, "ownerUsername", "profileName", "author", "authorText", "owner.username", "username")
    profile = first(it, "ownerProfileUrl", "profileUrl", "authorUrl", "authorChannelUrl", "owner.url")
    if not profile and platform == "instagram" and username:
        profile = f"https://www.instagram.com/{username}/"
    return {
        "platform": platform,
        "post_url": first(it, "postUrl", "facebookUrl", "inputUrl", "videoUrl", "url"),
        "username": username,
        "profile_url": profile,
        "comment": first(it, "text", "comment", "commentText", "content"),
        "likes": first(it, "likesCount", "likes", "voteCount", "likeCount"),
        "timestamp": first(it, "timestamp", "date", "publishedTimeText", "createdAt"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("posts")
    ap.add_argument("output")
    ap.add_argument("--platform", choices=list(PRESETS), default="instagram")
    ap.add_argument("--max", type=int, default=200, help="每批最多抓取的评论数")
    ap.add_argument("--actor", help="自定义 Actor，如 作者~actor名")
    ap.add_argument("--input-json", help="自定义 Actor 的输入 JSON（会自动加入 startUrls）")
    a = ap.parse_args()

    token = os.environ.get("APIFY_TOKEN")
    if not token:
        sys.exit("缺少 APIFY_TOKEN。请先 export APIFY_TOKEN=你的token，或改用 Apify 网页端手动抓取后导出 CSV。")

    urls = [l.strip() for l in open(a.posts, encoding="utf-8") if l.strip() and not l.startswith("#")]
    if a.actor:
        actor = a.actor
        payload = json.loads(a.input_json or "{}")
        payload.setdefault("startUrls", [{"url": u} for u in urls])
    else:
        preset = PRESETS[a.platform]
        actor, payload = preset["actor"], preset["input"](urls, a.max)

    req = urllib.request.Request(
        API.format(actor=actor, token=token),
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=660) as r:
            items = json.loads(r.read().decode())
    except Exception as e:
        sys.exit(f"Apify 调用失败：{e}。请检查 Token、Actor 名称和参数（以 Apify 页面为准）。")

    rows, seen = [], set()
    for it in items:
        row = normalize(a.platform, it)
        key = (row["username"], row["comment"])
        if not row["comment"] or key in seen:
            continue
        seen.add(key)
        rows.append(row)

    with open(a.output, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["platform", "post_url", "username", "profile_url", "comment", "likes", "timestamp"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(urls)} 个帖子，抓到 {len(items)} 条，去重后 {len(rows)} 条评论 → {a.output}")


if __name__ == "__main__":
    main()
