"""邮箱验证：语法 + 域名 MX 记录 + 通用/免费邮箱标记。leads_enriched.csv → leads_verified.csv

用法：
    pip install dnspython
    python verify_emails.py leads_enriched.csv leads_verified.csv

email_status：
    ok      语法正确、域名有 MX、非免费邮箱
    risky   语法正确、有 MX，但是免费邮箱（gmail 等）或通用邮箱（info@ 等）
    invalid 无邮箱 / 语法错误 / 域名无 MX
说明：MX 检查只能确认"这个域名能收信"，不能保证邮箱一定存在。
大批量发送前，建议再用发信工具自带的验证或 NeverBounce、ZeroBounce 等服务复核。
"""
import argparse
import csv
import re
from functools import lru_cache

import dns.resolver

SYNTAX = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
FREE = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "gmx.de", "gmx.net",
        "web.de", "aol.com", "icloud.com", "mail.ru", "yandex.ru", "qq.com", "163.com",
        "live.com", "t-online.de", "libero.it", "orange.fr", "free.fr"}
ROLE = ("info", "sales", "office", "contact", "kontakt", "hello", "admin",
        "service", "support", "mail", "post", "team", "enquiries", "inquiry")


@lru_cache(maxsize=None)
def has_mx(domain):
    try:
        return len(dns.resolver.resolve(domain, "MX", lifetime=8)) > 0
    except Exception:
        return False


def check(email):
    email = (email or "").strip().lower()
    if not email:
        return {"valid_syntax": "", "has_mx": "", "is_role": "", "is_free": "", "email_status": "invalid"}
    ok_syntax = bool(SYNTAX.match(email))
    domain = email.split("@")[-1]
    mx = has_mx(domain) if ok_syntax else False
    role = email.split("@")[0].startswith(ROLE)
    free = domain in FREE
    if not ok_syntax or not mx:
        status = "invalid"
    elif free or role:
        status = "risky"
    else:
        status = "ok"
    return {"valid_syntax": ok_syntax, "has_mx": mx, "is_role": role, "is_free": free, "email_status": status}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    a = ap.parse_args()

    with open(a.input, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r.update(check(r.get("email")))

    fields = list(rows[0].keys()) if rows else []
    with open(a.output, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print(dict(Counter(r["email_status"] for r in rows)), "→", a.output)


if __name__ == "__main__":
    main()
