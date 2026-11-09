"""合并个性化首句 + 质量检查 → 可导入发信工具的 CSV

用法：
    python merge_check.py leads.csv personalization.jsonl sequence.md send_ready.csv

leads.csv 需含：name 或 company_name、email、domain（或 website）
personalization.jsonl 每行：{"domain": "...", "personalization": "...", "note": "..."}
输出：
    send_ready.csv  字段 email, first_name, company_name, website, personalization
    qa_report.txt   不合格行和原因
"""
import argparse
import csv
import json
import re
from urllib.parse import urlparse

SPAM = ["free", "guarantee", "100%", "best price", "cheap", "urgent", "act now",
        "risk-free", "no obligation", "winner", "!!"]
BANNED_OPENERS = ["hope this email finds you", "i was impressed", "amazing company",
                  "we are a professional manufacturer", "dear sir"]
LEGAL_SUFFIX = re.compile(r"\b(gmbh|ltd|limited|inc|llc|s\.?a\.?|s\.?l\.?|b\.?v\.?|co\.?|kg|ag|srl|spa|sarl)\b\.?", re.I)


def domain_of(row):
    d = row.get("domain") or row.get("website") or ""
    if d and not d.startswith("http"):
        d = "http://" + d
    host = urlparse(d).netloc.lower() if d else ""
    return host[4:] if host.startswith("www.") else host


def clean_company(name):
    name = LEGAL_SUFFIX.sub("", name or "")
    return re.sub(r"\s{2,}", " ", name).strip(" ,.-&")


def check_text(text, max_words=None):
    issues = []
    low = text.lower()
    for w in SPAM:
        if w in low:
            issues.append(f"垃圾词:{w}")
    for b in BANNED_OPENERS:
        if b in low:
            issues.append(f"禁用套话:{b}")
    if re.search(r"\b[A-Z]{6,}\b", text):  # 6 字母以上全大写才算，避免误伤 LFGB、BSCI 等认证缩写
        issues.append("含全大写单词")
    n = len(text.split())
    if max_words and n > max_words:
        issues.append(f"{n}词超过{max_words}")
    return issues


def check_sequence(path):
    issues = []
    text = open(path, encoding="utf-8").read()
    parts = re.split(r"(?im)^#+\s*(?:email|第)\s*\d", text)[1:] or [text]
    limits = [90, 70, 50, 50]
    for i, p in enumerate(parts[:4]):
        body = re.sub(r"(?im)^(subject|标题).*$", "", p)
        body = re.sub(r"\{\{\w+\}\}", "X", body)
        lim = limits[i] if i < len(limits) else None
        # 邮件正文词数（粗算，去掉 Markdown 记号）
        words = len(re.sub(r"[#*`>\-]", " ", body).split())
        if lim and words > lim + 15:  # 留 15 词给签名和退订
            issues.append(f"第{i+1}封约{words}词，超过建议上限{lim}")
        for x in check_text(body):
            issues.append(f"第{i+1}封 {x}")
        if "reply" not in body.lower() and "unsubscribe" not in body.lower():
            issues.append(f"第{i+1}封缺少退订说明")
    if "{{personalization}}" not in text:
        issues.append("序列中没有使用 {{personalization}} 变量")
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("leads")
    ap.add_argument("jsonl")
    ap.add_argument("sequence")
    ap.add_argument("output")
    a = ap.parse_args()

    pers = {}
    with open(a.jsonl, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                o = json.loads(line)
                pers[o.get("domain", "").lower().removeprefix("www.")] = o

    with open(a.leads, encoding="utf-8-sig") as f:
        leads = list(csv.DictReader(f))

    ready, report = [], []
    for r in leads:
        email = (r.get("email") or "").strip()
        if not email:
            continue
        dom = domain_of(r)
        p = pers.get(dom, {})
        text = (p.get("personalization") or "").strip()
        company = clean_company(r.get("company_name") or r.get("name") or "")
        issues = []
        if not text:
            issues.append("缺少个性化首句" + (f"（{p.get('note')}）" if p.get("note") else ""))
        else:
            issues += check_text(text, max_words=30)
            if len(text.split()) < 10:
                issues.append("首句太短，可能不够具体")
        if issues:
            report.append(f"{company} <{email}>: " + "；".join(issues))
            continue
        ready.append({
            "email": email,
            "first_name": r.get("first_name", ""),
            "company_name": company,
            "website": r.get("website", ""),
            "personalization": text,
        })

    seq_issues = check_sequence(a.sequence)

    with open(a.output, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["email", "first_name", "company_name", "website", "personalization"])
        w.writeheader()
        w.writerows(ready)
    with open("qa_report.txt", "w", encoding="utf-8") as f:
        f.write(f"可发送 {len(ready)} 家；需修改 {len(report)} 家\n\n")
        f.write("【序列模板问题】\n" + ("\n".join(seq_issues) or "无") + "\n\n")
        f.write("【逐行问题】\n" + ("\n".join(report) or "无") + "\n")
    print(f"可发送 {len(ready)}，需修改 {len(report)}，序列问题 {len(seq_issues)} → {a.output} / qa_report.txt")


if __name__ == "__main__":
    main()
