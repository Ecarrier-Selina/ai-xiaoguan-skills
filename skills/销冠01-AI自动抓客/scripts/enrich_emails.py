"""补邮箱：读取公司公开官网首页和联系页，提取公开邮箱。leads_clean.csv → leads_enriched.csv

用法：
    python enrich_emails.py leads_clean.csv leads_enriched.csv [--workers 8]

只访问公开页面，不登录、不绕过验证码。每家最多请求 6 个页面。
新增字段：emails（全部找到的邮箱，; 分隔）、email（推荐的一个）、email_source（来源页面）
"""
import argparse
import csv
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

import requests

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CONTACT_HINTS = ["contact", "kontakt", "contacto", "contatti", "impressum",
                 "about", "ueber-uns", "about-us", "imprint", "legal"]
JUNK = ("example.", "sentry", "wixpress", "domain.", "email.com", "yourname",
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
PREFERRED = ["purchas", "einkauf", "buyer", "sourcing", "procure", "compras",
             "sales", "vertrieb", "info", "office", "contact", "kontakt"]
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; lead-research/1.0)"}


def fetch(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        if r.ok and "text/html" in r.headers.get("Content-Type", ""):
            return r.text
    except requests.RequestException:
        pass
    return ""


def extract(html):
    html = re.sub(r"\s*[\[\(]\s*at\s*[\]\)]\s*", "@", html, flags=re.I)
    html = re.sub(r"\s*[\[\(]\s*dot\s*[\]\)]\s*", ".", html, flags=re.I)
    found = set()
    for m in EMAIL_RE.findall(html):
        e = m.lower().strip(".")
        if not any(j in e for j in JUNK):
            found.add(e)
    return found


def contact_links(base, html):
    links = re.findall(r'href=["\']([^"\'#]+)["\']', html, flags=re.I)
    out = []
    for l in links:
        low = l.lower()
        if any(h in low for h in CONTACT_HINTS):
            full = urljoin(base, l)
            if full.startswith("http") and full not in out:
                out.append(full)
    return out[:5]


def pick(emails, domain):
    if not emails:
        return ""
    same = [e for e in emails if e.split("@")[1].endswith(domain)] or list(emails)
    for p in PREFERRED:
        for e in same:
            if e.split("@")[0].startswith(p):
                return e
    return sorted(same)[0]


def enrich(row):
    domain = row.get("domain") or ""
    site = row.get("website") or ""
    if not site.startswith("http"):
        site = "https://" + site
    emails, source = set(), ""
    home = fetch(site)
    if home:
        emails |= extract(home)
        if emails:
            source = site
        for link in contact_links(site, home):
            if len(emails) >= 3:
                break
            got = extract(fetch(link))
            if got and not source:
                source = link
            emails |= got
    row["emails"] = "; ".join(sorted(emails))
    row["email"] = pick(emails, domain)
    row["email_source"] = source
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()

    with open(a.input, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit("输入为空")

    with ThreadPoolExecutor(a.workers) as ex:
        rows = list(ex.map(enrich, rows))

    fields = list(rows[0].keys())
    with open(a.output, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    hit = sum(1 for r in rows if r["email"])
    print(f"共 {len(rows)} 家，找到邮箱 {hit} 家 → {a.output}")


if __name__ == "__main__":
    main()
