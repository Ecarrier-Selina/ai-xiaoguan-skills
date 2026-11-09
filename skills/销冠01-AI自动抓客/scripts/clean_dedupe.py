"""清洗去重：leads_raw.csv → leads_clean.csv

用法：
    python clean_dedupe.py leads_raw.csv leads_clean.csv [--exclude exclude.txt] [--existing existing.csv]

规则：无官网剔除；平台站剔除；同域名/同电话去重；命中排除词剔除；与已有客户重复剔除。
剔除明细写入 <输出名>_removed.csv，方便复核。
"""
import argparse
import csv
import re
from urllib.parse import urlparse

PLATFORM_DOMAINS = {
    "amazon", "alibaba", "aliexpress", "made-in-china", "ebay", "etsy", "walmart",
    "facebook", "instagram", "linkedin", "twitter", "x", "youtube", "tiktok",
    "google", "yelp", "tripadvisor", "booking", "wix", "business.site", "linktr",
}
DEFAULT_EXCLUDE = ["manufacturer", "factory", "oem", "china", "co., ltd"]


def domain_of(url):
    if not url:
        return ""
    if not url.startswith("http"):
        url = "http://" + url
    host = urlparse(url).netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def is_platform(dom):
    parts = dom.split(".")
    return any(p in PLATFORM_DOMAINS for p in parts) or dom.endswith("business.site")


def norm_phone(p):
    return re.sub(r"\D", "", p or "")[-9:]  # 取后9位，消除国家码写法差异


def load_words(path):
    if not path:
        return DEFAULT_EXCLUDE
    with open(path, encoding="utf-8") as f:
        return [w.strip().lower() for w in f if w.strip()]


def load_existing(path):
    doms, names = set(), set()
    if not path:
        return doms, names
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d = domain_of(r.get("website", ""))
            if d:
                doms.add(d)
            n = (r.get("name") or r.get("company") or "").strip().lower()
            if n:
                names.add(n)
    return doms, names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--exclude")
    ap.add_argument("--existing")
    a = ap.parse_args()

    words = load_words(a.exclude)
    ex_doms, ex_names = load_existing(a.existing)

    with open(a.input, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys()) if rows else []

    keep, removed = [], []
    seen_dom, seen_phone = set(), set()
    for r in rows:
        dom = domain_of(r.get("website", ""))
        text = f"{r.get('name', '')} {r.get('category', '')}".lower()
        ph = norm_phone(r.get("phone", ""))
        reason = ""
        if not dom:
            reason = "无官网"
        elif is_platform(dom):
            reason = "平台站"
        elif any(w in text for w in words):
            reason = "命中排除词"
        elif dom in ex_doms or r.get("name", "").strip().lower() in ex_names:
            reason = "已有客户"
        elif dom in seen_dom or (ph and ph in seen_phone):
            reason = "重复"
        if reason:
            removed.append({**r, "removed_reason": reason})
            continue
        seen_dom.add(dom)
        if ph:
            seen_phone.add(ph)
        r["domain"] = dom
        keep.append(r)

    out_fields = fields + (["domain"] if "domain" not in fields else [])
    with open(a.output, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=out_fields)
        w.writeheader()
        w.writerows(keep)
    rem_path = a.output.rsplit(".", 1)[0] + "_removed.csv"
    with open(rem_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields + ["removed_reason"])
        w.writeheader()
        w.writerows(removed)

    stats = {}
    for r in removed:
        stats[r["removed_reason"]] = stats.get(r["removed_reason"], 0) + 1
    print(f"原始 {len(rows)} → 保留 {len(keep)}；剔除 {len(removed)} {stats}")


if __name__ == "__main__":
    main()
