"""聊天记录批量统计：读取 WhatsApp 导出的 .txt（或按同样格式整理的文本），输出每段对话的统计和去隐私精简文本

用法：
    python chat_stats.py chats/ --me "Lily" [--me "Lily Wang"] [--out chat_summary.csv] [--dayfirst]

支持的行格式（WhatsApp 安卓、iOS 导出常见格式）：
    12/10/2026, 14:05 - Lily: Hello ...
    [12/10/2026, 14:05:33] Lily: Hello ...
    2026-10-12 14:05 Lily: Hello ...
--dayfirst：日期是"日/月/年"时加上（默认"月/日/年"，遇到月份大于 12 会自动改为日在前）
输出：
    chat_summary.csv          每段对话一行统计
    clean/<文件名>.txt         去掉电话、邮箱后的精简文本，供 AI 逐段阅读
"""
import argparse
import csv
import os
import re
import statistics
import sys
from datetime import datetime

LINE_PATTERNS = [
    re.compile(r"^\[?(\d{1,4}[./-]\d{1,2}[./-]\d{1,4}),?\s+(\d{1,2}:\d{2}(?::\d{2})?)\s*(?:[AaPp]\.?[Mm]\.?)?\]?\s*(?:-\s*)?([^:]{1,40}):\s(.*)$"),
]
KEYWORDS = {
    "price": r"\b(price|prices|quote|quotation|cost|discount|cheaper|expensive)\b|价格|报价",
    "sample": r"\bsamples?\b|样品",
    "moq": r"\bmoq\b|minimum order|起订",
    "payment": r"\b(payment|deposit|t/t|l/c|invoice|pi|balance)\b|付款|定金",
    "cert": r"\b(certificate|certification|ce|fda|lfgb|iso|test report)\b|认证|检测",
    "delivery": r"\b(lead time|delivery|shipping|ship|freight)\b|交期|运费",
}
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def parse_dt(d, t, dayfirst):
    parts = re.split(r"[./-]", d)
    if len(parts[0]) == 4:  # 年在前
        y, m, dd = parts
    else:
        a, b, y = parts
        if dayfirst or int(a) > 12:
            dd, m = a, b
        else:
            m, dd = a, b
    y = int(y) + (2000 if len(y) == 2 else 0)
    fmt = "%H:%M:%S" if t.count(":") == 2 else "%H:%M"
    tm = datetime.strptime(t, fmt).time()
    return datetime(int(y), int(m), int(dd), tm.hour, tm.minute, tm.second)


def parse_file(path, dayfirst):
    msgs = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip().replace(chr(0x200E), "").replace(chr(0x202F), " ")  # 去掉 WhatsApp 导出里的隐藏字符
            m = None
            for p in LINE_PATTERNS:
                m = p.match(line)
                if m:
                    break
            if m:
                try:
                    dt = parse_dt(m.group(1), m.group(2), dayfirst)
                except ValueError:
                    continue
                msgs.append({"dt": dt, "who": m.group(3).strip(), "text": m.group(4)})
            elif msgs and line:
                msgs[-1]["text"] += " " + line  # 多行消息
    return msgs


def hours(a, b):
    return (b - a).total_seconds() / 3600


def analyse(msgs, me_names):
    me = {n.lower() for n in me_names}
    is_me = lambda m: m["who"].lower() in me
    my_resp, cust_resp = [], []
    first_reply = None
    for prev, cur in zip(msgs, msgs[1:]):
        if is_me(prev) != is_me(cur):
            h = hours(prev["dt"], cur["dt"])
            (my_resp if is_me(cur) else cust_resp).append(h)
            if first_reply is None and is_me(cur) and not is_me(msgs[0]):
                first_reply = h
    text = " ".join(m["text"] for m in msgs).lower()
    kw = {k: len(re.findall(v, text)) for k, v in KEYWORDS.items()}
    last = msgs[-1]
    return {
        "messages": len(msgs),
        "my_messages": sum(1 for m in msgs if is_me(m)),
        "customer_messages": sum(1 for m in msgs if not is_me(m)),
        "started": msgs[0]["dt"].strftime("%Y-%m-%d"),
        "last_date": last["dt"].strftime("%Y-%m-%d"),
        "days_since_last": (datetime.now() - last["dt"]).days,
        "last_sender": "我方" if is_me(last) else "客户",
        "first_reply_h": round(first_reply, 1) if first_reply is not None else "",
        "my_avg_reply_h": round(statistics.mean(my_resp), 1) if my_resp else "",
        "my_replies_over_24h": sum(1 for h in my_resp if h > 24),
        "customer_avg_reply_h": round(statistics.mean(cust_resp), 1) if cust_resp else "",
        **{f"kw_{k}": v for k, v in kw.items()},
    }


def clean_text(msgs, me_names):
    me = {n.lower() for n in me_names}
    out = []
    for m in msgs:
        role = "我方" if m["who"].lower() in me else "客户"
        t = EMAIL.sub("[邮箱]", PHONE.sub("[电话]", m["text"]))
        out.append(f"{m['dt']:%Y-%m-%d %H:%M} {role}: {t}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--me", action="append", required=True, help="我方在聊天中的显示名，可写多个")
    ap.add_argument("--out", default="chat_summary.csv")
    ap.add_argument("--dayfirst", action="store_true")
    a = ap.parse_args()

    files = sorted(f for f in os.listdir(a.folder) if f.lower().endswith(".txt"))
    if not files:
        sys.exit("文件夹里没有 .txt 聊天记录")
    os.makedirs("clean", exist_ok=True)
    rows, skipped = [], []
    for fn in files:
        msgs = parse_file(os.path.join(a.folder, fn), a.dayfirst)
        if len(msgs) < 2:
            skipped.append(fn)
            continue
        rows.append({"chat": fn, **analyse(msgs, a.me)})
        with open(os.path.join("clean", fn), "w", encoding="utf-8") as f:
            f.write(clean_text(msgs, a.me))

    if not rows:
        sys.exit("没有识别到有效对话，请检查日期格式或 --me 名字")
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    replies = [r["first_reply_h"] for r in rows if r["first_reply_h"] != ""]
    slow = sum(1 for r in rows if r["my_replies_over_24h"] > 0)
    print(f"对话 {len(rows)} 段；首次回复中位数 {statistics.median(replies):.1f} 小时" if replies else f"对话 {len(rows)} 段")
    print(f"有过超过 24 小时才回复的对话：{slow} 段；最后一条由我方发出：{sum(1 for r in rows if r['last_sender']=='我方')} 段")
    if skipped:
        print("未识别（消息少于 2 条或格式不符）：" + "、".join(skipped))
    print(f"→ {a.out}，精简文本在 clean/ 文件夹")


if __name__ == "__main__":
    main()
