"""询盘转化漏斗：inquiry_log.csv → funnel.md

用法：
    python funnel.py inquiry_log.csv [--out funnel.md]

字段（模板见 templates/inquiry_log.csv）：
    inquiry_id, inquiry_time, channel, country, product, first_reply_time, quote_date, sample_date, order_date, lost_reason
时间格式：2026-08-03 09:12 或 2026-08-03；留空表示没有走到这一步。
"""
import argparse
import csv
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime

STAGES = [("first_reply_time", "已回复"), ("quote_date", "已报价"), ("sample_date", "已寄样"), ("order_date", "已下单")]


def dt(s):
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def days(a, b):
    """按日历日计算间隔，避免"当天上午询盘、次日报价"被算成 0 天"""
    return (dt(b).date() - dt(a).date()).days


def med(vals):
    return f"{statistics.median(vals):.1f}" if vals else "—"


def pct(a, b):
    return f"{a / b * 100:.0f}%" if b else "—"


def funnel_rows(rows):
    counts = [len(rows)] + [sum(1 for r in rows if dt(r.get(k))) for k, _ in STAGES]
    reply_h = [(dt(r["first_reply_time"]) - dt(r["inquiry_time"])).total_seconds() / 3600
               for r in rows if dt(r.get("first_reply_time")) and dt(r.get("inquiry_time"))]
    quote_d = [days(r["inquiry_time"], r["quote_date"]) for r in rows if dt(r.get("quote_date")) and dt(r.get("inquiry_time"))]
    sample_d = [days(r["quote_date"], r["sample_date"]) for r in rows if dt(r.get("sample_date")) and dt(r.get("quote_date"))]
    order_d = [days(r["inquiry_time"], r["order_date"]) for r in rows if dt(r.get("order_date")) and dt(r.get("inquiry_time"))]
    return counts, {"reply_h": reply_h, "quote_d": quote_d, "sample_d": sample_d, "order_d": order_d}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--out", default="funnel.md")
    a = ap.parse_args()
    with open(a.input, encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if dt(r.get("inquiry_time"))]
    if not rows:
        sys.exit("没有可用的询盘记录（inquiry_time 为空或格式不对）")

    counts, t = funnel_rows(rows)
    names = ["询盘"] + [n for _, n in STAGES]
    timing = ["", f"首次回复 {med(t['reply_h'])} 小时", f"询盘到报价 {med(t['quote_d'])} 天",
              f"报价到寄样 {med(t['sample_d'])} 天", f"询盘到下单 {med(t['order_d'])} 天"]
    out = ["## 转化漏斗", "", "| 环节 | 数量 | 较上一步 | 较询盘 | 中位用时 |", "|---|---|---|---|---|"]
    for i, (n, c) in enumerate(zip(names, counts)):
        out.append(f"| {n} | {c} | {pct(c, counts[i-1]) if i else '—'} | {pct(c, counts[0])} | {timing[i]} |")

    out += ["", "## 按渠道", "", "| 渠道 | 询盘 | 报价 | 下单 | 成交率 | 首次回复中位(小时) |", "|---|---|---|---|---|---|"]
    by = defaultdict(list)
    for r in rows:
        by[r.get("channel") or "未注明"].append(r)
    for ch, rs in sorted(by.items(), key=lambda x: -len(x[1])):
        c, tt = funnel_rows(rs)
        out.append(f"| {ch} | {c[0]} | {c[2]} | {c[4]} | {pct(c[4], c[0])} | {med(tt['reply_h'])} |")

    fast, slow = [], []
    for r in rows:
        a_, b_ = dt(r.get("inquiry_time")), dt(r.get("first_reply_time"))
        if a_ and b_:
            h = (b_ - a_).total_seconds() / 3600
            (fast if h <= 1 else slow if h > 24 else []).append(bool(dt(r.get("order_date"))))
    out += ["", "## 回复速度与成交", "",
            f"- 1 小时内回复：{len(fast)} 条，成交率 {pct(sum(fast), len(fast))}",
            f"- 超过 24 小时回复：{len(slow)} 条，成交率 {pct(sum(slow), len(slow))}"]

    lost = Counter((r.get("lost_reason") or "").strip() for r in rows if not dt(r.get("order_date")) and (r.get("lost_reason") or "").strip())
    if lost:
        out += ["", "## 未成交原因", "", "| 原因 | 次数 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in lost.most_common()]
    if len(rows) < 20:
        out += ["", f"注意：只有 {len(rows)} 条询盘，样本偏少，结论仅供参考。"]

    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f"询盘 {counts[0]} → 下单 {counts[4]}（{pct(counts[4], counts[0])}）→ {a.out}")


if __name__ == "__main__":
    main()
