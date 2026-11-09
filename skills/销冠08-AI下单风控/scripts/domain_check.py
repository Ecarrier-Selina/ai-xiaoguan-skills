"""域名与邮箱核查：查域名注册时间、注册商、MX 记录，比较邮箱域名与官网域名

用法：
    pip install requests dnspython
    python domain_check.py --email buyer@abc-trade.com --website https://www.abc-trade.com
    python domain_check.py --email buyer@abc-trade.com --rdap-json saved.json   # 离线：用已保存的 RDAP 结果

数据来源：RDAP（ICANN 规定的域名注册数据查询协议），通过 https://rdap.org 转发到各注册局。
部分国家域名（如部分 .cn、.de 等）不提供注册日期，此时结果为"未公开"，请手动到 lookup.icann.org 或当地注册局查询。
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urlparse

FREE = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com", "aol.com", "icloud.com",
        "mail.ru", "yandex.ru", "yandex.com", "gmx.de", "gmx.net", "web.de", "qq.com", "163.com", "126.com",
        "protonmail.com", "proton.me", "zoho.com", "inbox.ru", "bk.ru", "list.ru"}


def host_of(s):
    if not s:
        return ""
    if "@" in s:
        return s.split("@")[-1].lower().strip()
    if not s.startswith("http"):
        s = "http://" + s
    h = urlparse(s).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def registrable(host):
    """粗略取主域名：abc.co.uk / abc.com.cn 这类二级后缀保留三段"""
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in {"co", "com", "net", "org", "gov", "ac", "edu"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def lookalike(a, b):
    """两个域名是否只差一两个字符（仿冒域名）"""
    if a == b or not a or not b:
        return False
    if abs(len(a) - len(b)) > 2:
        return False
    swaps = str.maketrans({"0": "o", "1": "l", "i": "l"})  # 常见替换：0↔o、1/i↔l
    if a.replace("rn", "m").translate(swaps) == b.replace("rn", "m").translate(swaps):
        return True
    # 编辑距离 ≤ 2
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] <= 2


def rdap(domain, saved=None):
    if saved:
        with open(saved, encoding="utf-8") as f:
            return json.load(f)
    import requests
    r = requests.get(f"https://rdap.org/domain/{domain}", timeout=15,
                     headers={"Accept": "application/rdap+json"})
    if r.status_code == 404:
        return {"_error": "注册局未返回该域名（可能未注册，或该后缀不支持 RDAP）"}
    r.raise_for_status()
    return r.json()


def parse_rdap(data):
    out = {"created": None, "registrar": None, "status": data.get("status", [])}
    for ev in data.get("events", []):
        if ev.get("eventAction") == "registration":
            out["created"] = ev.get("eventDate")
    for ent in data.get("entities", []):
        if "registrar" in ent.get("roles", []):
            for item in ent.get("vcardArray", [None, []])[1]:
                if item[0] == "fn":
                    out["registrar"] = item[3]
    return out


def has_mx(domain):
    try:
        import dns.resolver
        return len(dns.resolver.resolve(domain, "MX", lifetime=8)) > 0
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    ap.add_argument("--website")
    ap.add_argument("--rdap-json", help="已保存的 RDAP 查询结果（离线使用）")
    a = ap.parse_args()
    if not a.email and not a.website:
        sys.exit("至少提供 --email 或 --website")

    email_dom = registrable(host_of(a.email)) if a.email else ""
    site_dom = registrable(host_of(a.website)) if a.website else ""
    target = email_dom if email_dom and email_dom not in FREE else site_dom
    flags, report = [], {"email_domain": email_dom, "website_domain": site_dom, "checked_domain": target}

    if email_dom in FREE:
        flags.append("免费邮箱：本身不等于诈骗，但若对方自称大公司采购，需重点核实")
    if email_dom and site_dom and email_dom not in FREE and email_dom != site_dom:
        if lookalike(email_dom.split(".")[0], site_dom.split(".")[0]):
            flags.append(f"疑似仿冒域名：邮箱 {email_dom} 与官网 {site_dom} 只差一两个字符")
        else:
            flags.append(f"邮箱域名 {email_dom} 与官网域名 {site_dom} 不一致")

    if target:
        try:
            info = parse_rdap(rdap(target, a.rdap_json))
            report.update(info)
            if info["created"]:
                created = datetime.fromisoformat(info["created"].replace("Z", "+00:00"))
                age = (datetime.now(timezone.utc) - created).days
                report["age_days"] = age
                if age < 180:
                    flags.append(f"域名注册仅 {age} 天（不足半年），是常见诈骗信号之一")
                elif age < 365:
                    flags.append(f"域名注册 {age} 天（不足一年），需结合其他信息判断")
            else:
                report["created"] = "未公开"
        except Exception as e:
            report["rdap_error"] = f"查询失败：{e}。请到 lookup.icann.org 手动查询"
        if a.email and email_dom not in FREE:
            report["email_domain_has_mx"] = has_mx(email_dom)
            if not report["email_domain_has_mx"]:
                flags.append(f"邮箱域名 {email_dom} 查不到收信记录（MX），该邮箱可能无法正常收信")

    report["flags"] = flags or ["未发现明显异常（仍需结合其他核查项判断）"]
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
