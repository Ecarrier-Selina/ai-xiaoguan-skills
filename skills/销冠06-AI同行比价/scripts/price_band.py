"""同行价格整理：prices.csv → 价格带统计（Markdown + CSV）

用法：
    python price_band.py prices.csv --rate USD=1 --rate CNY=0.14 --rate EUR=1.08 [--out price_band.md] [--our 4.3]

prices.csv 字段（表头必须有前 6 个）：
    source, supplier, product, spec, price, currency, unit, moq, incoterm, url, note
    - source：建议写 国际站 / 中国制造网 / 1688 / 零售 / 海关 等
    - price：可以写区间，如 "3.8-4.5"，脚本取中间值，并在明细里保留原文
    - currency：USD / CNY / EUR ……，必须能在 --rate 中找到
--rate：1 单位该币种 = 多少美元
--our：我方拟报价（美元），会标出它在整体价格带中的位置
"""
import argparse
import csv
import re
import statistics
import sys


def parse_price(raw):
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(raw).replace(",", ""))]
    if not nums:
        return None
    return sum(nums[:2]) / len(nums[:2])  # 区间取中间值


def quantile(sorted_vals, q):
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo, hi = int(pos), min(int(pos) + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def band(vals):
    v = sorted(vals)
    return {
        "n": len(v), "min": v[0], "p25": quantile(v, 0.25),
        "median": statistics.median(v), "p75": quantile(v, 0.75), "max": v[-1],
    }


def position(our, b):
    if our < b["p25"]:
        return "低于 25 分位：低价区间"
    if our <= b["p75"]:
        return "25–75 分位之间：主流区间"
    return "高于 75 分位：高价区间"


EXPORT_HINTS = ("国际站", "中国制造网", "alibaba", "made-in-china", "mic", "global sources", "环球资源")


def is_export(source):
    """对外标价类来源；1688、零售、海关价格层级不同，不与之合并计算"""
    s = (source or "").lower()
    return any(h in s for h in EXPORT_HINTS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--rate", action="append", default=[], help="币种=对美元汇率，如 CNY=0.14")
    ap.add_argument("--out", default="price_band.md")
    ap.add_argument("--our", type=float, help="我方拟报价（美元）")
    a = ap.parse_args()

    rates = {"USD": 1.0}
    for r in a.rate:
        k, v = r.split("=")
        rates[k.strip().upper()] = float(v)

    with open(a.input, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit("输入为空")

    detail, problems, groups = [], [], {}
    for i, r in enumerate(rows, start=2):
        p = parse_price(r.get("price"))
        cur = (r.get("currency") or "USD").strip().upper()
        if p is None:
            problems.append(f"第{i}行价格无法识别：{r.get('price')}")
            continue
        if cur not in rates:
            problems.append(f"第{i}行币种 {cur} 没有汇率，请用 --rate {cur}=x 补充")
            continue
        usd = round(p * rates[cur], 4)
        r["usd"] = usd
        detail.append(r)
        groups.setdefault(r.get("source") or "未注明", []).append(usd)

    if not detail:
        sys.exit("没有可用的价格样本：\n" + "\n".join(problems))

    lines = ["## 价格样本表", "",
             "| 来源 | 同行 | 规格 | 原价 | 换算后单价(USD) | MOQ | 贸易术语 | 备注 |",
             "|---|---|---|---|---|---|---|---|"]
    for r in detail:
        lines.append(f"| {r.get('source','')} | {r.get('supplier','')} | {r.get('spec','')} | "
                     f"{r.get('price','')} {r.get('currency','')} | {r['usd']:.2f} | {r.get('moq','')} | "
                     f"{r.get('incoterm','')} | {r.get('note','')} |")

    lines += ["", "## 价格带（USD）", "",
              "| 来源 | 样本数 | 最低 | 25分位 | 中位数 | 75分位 | 最高 |",
              "|---|---|---|---|---|---|---|"]
    stats_rows = []
    export_vals = [v for k, vs in groups.items() if is_export(k) for v in vs]
    extra = [("对外标价合计", export_vals)] if export_vals and len(groups) > 1 else []
    for name, vals in list(groups.items()) + extra:
        b = band(vals)
        flag = "（样本不足）" if b["n"] < 5 else ""
        lines.append(f"| {name}{flag} | {b['n']} | {b['min']:.2f} | {b['p25']:.2f} | "
                     f"{b['median']:.2f} | {b['p75']:.2f} | {b['max']:.2f} |")
        stats_rows.append({"source": name, **{k: round(v, 4) if isinstance(v, float) else v for k, v in b.items()}})

    if a.our is not None:
        base = export_vals or [r["usd"] for r in detail]
        label = "对外标价（国际站、中国制造网等）" if export_vals else "全部样本"
        lines += ["", f"我方拟报价 {a.our:.2f} USD，对照{label}：{position(a.our, band(base))}"]

    lines += ["", "说明：1688 出厂价、海外零售价、海关单价与对外标价不在同一价格层级，分组列出，不合并计算。",
              "提醒：平台标价不等于成交价；海关单价按 HS 编码汇总、规格混杂，只作数量级参考。"]
    if problems:
        lines += ["", "## 未计入的行", ""] + [f"- {p}" for p in problems]

    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    csv_out = a.out.rsplit(".", 1)[0] + "_stats.csv"
    with open(csv_out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["source", "n", "min", "p25", "median", "p75", "max"])
        w.writeheader()
        w.writerows(stats_rows)
    print(f"有效样本 {len(detail)}，未计入 {len(problems)} → {a.out} / {csv_out}")


if __name__ == "__main__":
    main()
