"""报价单文件生成：quote.json → Excel 报价单（可选同时生成 PDF）

用法：
    pip install openpyxl reportlab
    python make_quote.py quote.json --xlsx Quotation_Q2026-001.xlsx [--pdf Quotation_Q2026-001.pdf]

quote.json 示例：
{
  "seller": {"name": "ABC Kitchenware Co., Ltd.", "address": "Ningbo, China",
             "contact": "Lily Wang", "email": "lily@abc-kitchen.com", "phone": "+86 ..."},
  "buyer":  {"name": "Alpha Gastro GmbH", "contact": "Mr. Becker", "country": "Germany"},
  "quote_no": "Q2026-001", "date": "2026-11-03", "valid_days": 30, "currency": "USD",
  "incoterm": "FOB Ningbo", "payment": "30% T/T deposit, 70% against B/L copy",
  "lead_time": "25 days after deposit", "packing": "Export carton, 6 pcs/carton",
  "items": [
    {"item": "GN Pan 1/1", "model": "GN11-65", "spec": "SUS304, 0.8mm, 65mm depth",
     "image": "", "tiers": [{"moq": 500, "price": 4.60}, {"moq": 2000, "price": 4.35}]}
  ],
  "remarks": ["Prices exclude bank charges.", "Logo engraving available for orders above 1,000 pcs."]
}
说明：
- 每个产品可以有多档阶梯价（tiers），每档一行
- 有效期按 date + valid_days 自动算出到期日
- 缺少必填项（贸易术语、付款方式、交期、有效期、MOQ）时脚本会报错，不生成文件
"""
import argparse
import json
import sys
from datetime import date, timedelta

REQUIRED = ["quote_no", "date", "valid_days", "currency", "incoterm", "payment", "lead_time", "items"]


def load(path):
    with open(path, encoding="utf-8") as f:
        q = json.load(f)
    missing = [k for k in REQUIRED if not q.get(k)]
    for i, it in enumerate(q.get("items", []), 1):
        if not it.get("tiers"):
            missing.append(f"items[{i}].tiers")
        for t in it.get("tiers", []):
            if t.get("moq") in (None, "") or t.get("price") in (None, ""):
                missing.append(f"items[{i}] 的 moq/price")
    if missing:
        sys.exit("缺少必填信息，未生成文件：" + "、".join(missing))
    d = date.fromisoformat(q["date"])
    q["valid_until"] = (d + timedelta(days=int(q["valid_days"]))).isoformat()
    return q


def rows_of(q):
    out = []
    for n, it in enumerate(q["items"], 1):
        for k, t in enumerate(it["tiers"]):
            out.append([
                n if k == 0 else "", it.get("item", "") if k == 0 else "",
                it.get("model", "") if k == 0 else "", it.get("spec", "") if k == 0 else "",
                f"{int(t['moq']):,}", float(t["price"]),
            ])
    return out


def write_xlsx(q, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = Workbook()
    ws = wb.active
    ws.title = "Quotation"
    thin = Side(style="thin", color="BFBFBF")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill("solid", fgColor="1F3A5F")

    s, b = q.get("seller", {}), q.get("buyer", {})
    ws["A1"] = s.get("name", "")
    ws["A1"].font = Font(size=16, bold=True)
    ws["A2"] = " · ".join(x for x in [s.get("address"), s.get("email"), s.get("phone")] if x)
    ws["A4"] = "QUOTATION"
    ws["A4"].font = Font(size=14, bold=True)
    info = [
        ("Quotation No.", q["quote_no"]), ("Date", q["date"]), ("Valid until", q["valid_until"]),
        ("To", b.get("name", "")), ("Attn.", b.get("contact", "")), ("Country", b.get("country", "")),
    ]
    for i, (k, v) in enumerate(info, start=5):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value=v)

    start = 12
    headers = ["No.", "Item", "Model", "Specification", "MOQ / Qty (pcs)", f"Unit Price ({q['currency']})"]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start, column=c, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = box
    r = start
    for r, row in enumerate(rows_of(q), start=start + 1):
        for c, v in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.border = box
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if c == 6:
                cell.number_format = "#,##0.00"

    terms = [
        ("Incoterm", q["incoterm"]), ("Payment", q["payment"]), ("Lead time", q["lead_time"]),
        ("Packing", q.get("packing", "")), ("Validity", f"{q['valid_days']} days (until {q['valid_until']})"),
    ]
    t0 = r + 2
    ws.cell(row=t0, column=1, value="Terms").font = Font(bold=True, size=12)
    for i, (k, v) in enumerate(terms, start=t0 + 1):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value=v)
    rm0 = t0 + len(terms) + 2
    if q.get("remarks"):
        ws.cell(row=rm0, column=1, value="Remarks").font = Font(bold=True, size=12)
        for i, line in enumerate(q["remarks"], start=rm0 + 1):
            ws.cell(row=i, column=1, value=f"• {line}")
        rm0 += len(q["remarks"]) + 2
    ws.cell(row=rm0, column=1, value=f"Contact: {s.get('contact', '')}  {s.get('email', '')}")

    for col, w in zip("ABCDEF", [8, 22, 14, 38, 16, 18]):
        ws.column_dimensions[col].width = w
    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth = 1
    wb.save(path)


def write_pdf(q, path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st = getSampleStyleSheet()
    s, b = q.get("seller", {}), q.get("buyer", {})
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm)
    flow = [
        Paragraph(f"<b>{s.get('name', '')}</b>", st["Title"]),
        Paragraph(" · ".join(x for x in [s.get("address"), s.get("email"), s.get("phone")] if x), st["Normal"]),
        Spacer(1, 6 * mm), Paragraph("<b>QUOTATION</b>", st["Heading2"]),
        Paragraph(f"No. {q['quote_no']} &nbsp;&nbsp; Date {q['date']} &nbsp;&nbsp; Valid until {q['valid_until']}", st["Normal"]),
        Paragraph(f"To: {b.get('name', '')} &nbsp; Attn.: {b.get('contact', '')} &nbsp; {b.get('country', '')}", st["Normal"]),
        Spacer(1, 5 * mm),
    ]
    data = [["No.", "Item", "Model", "Specification", "MOQ / Qty", f"Price ({q['currency']})"]]
    for row in rows_of(q):
        data.append([str(row[0]), Paragraph(str(row[1]), st["Normal"]), str(row[2]),
                     Paragraph(str(row[3]), st["Normal"]), row[4], f"{row[5]:,.2f}"])
    t = Table(data, colWidths=[12 * mm, 32 * mm, 22 * mm, 58 * mm, 24 * mm, 26 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFBFBF")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (4, 1), (-1, -1), "RIGHT"),
    ]))
    flow += [t, Spacer(1, 6 * mm), Paragraph("<b>Terms</b>", st["Heading3"])]
    for k, v in [("Incoterm", q["incoterm"]), ("Payment", q["payment"]), ("Lead time", q["lead_time"]),
                 ("Packing", q.get("packing", "")), ("Validity", f"{q['valid_days']} days (until {q['valid_until']})")]:
        flow.append(Paragraph(f"<b>{k}:</b> {v}", st["Normal"]))
    if q.get("remarks"):
        flow += [Spacer(1, 4 * mm), Paragraph("<b>Remarks</b>", st["Heading3"])]
        flow += [Paragraph(f"• {x}", st["Normal"]) for x in q["remarks"]]
    flow += [Spacer(1, 6 * mm), Paragraph(f"Contact: {s.get('contact', '')} {s.get('email', '')}", st["Normal"])]
    doc.build(flow)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--pdf")
    a = ap.parse_args()
    q = load(a.input)
    write_xlsx(q, a.xlsx)
    msg = [a.xlsx]
    if a.pdf:
        write_pdf(q, a.pdf)
        msg.append(a.pdf)
    print("已生成：" + "、".join(msg) + f"（有效期至 {q['valid_until']}）")


if __name__ == "__main__":
    main()
