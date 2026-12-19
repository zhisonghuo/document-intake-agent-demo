"""Make the synthetic test documents and their answer sheet from test-set/documents.json.

Every company, person, product and price is made up. The same input always gives the same files.
expected.csv holds what each document really shows (an empty cell means "not in the document") and,
in "supplied", what a person would fill in on the card.

Usage: python tools/make_documents.py
"""
from __future__ import annotations

import csv
import io
import json
import random
from datetime import date
from pathlib import Path

import pypdfium2
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "test-set" / "documents.json"
OUT_DIR = ROOT / "test-set"
FIELDS = ["supplier", "stockNumber", "documentDate", "effectiveDate", "endDate", "currency", "revision"]
DATE_FIELDS = {"documentDate", "effectiveDate", "endDate"}
SCANNED = "T7"
FOOTER = "Synthetic document for demonstration"
GREY = colors.HexColor("#555555")


def printed_date(value: date, doc_type: str) -> str:
    """Technical sheets print '14 Sep 2026', everything else '14 September 2026'."""
    return f"{value.day} {value:%b %Y}" if doc_type == "technical_sheet" else f"{value.day} {value:%B %Y}"


def style(name: str, **kw) -> ParagraphStyle:
    return ParagraphStyle(name, **{"fontName": "Helvetica", "fontSize": 9.5, "leading": 13.5, **kw})


BODY = style("body")
SMALL = style("small", fontSize=8, leading=11, textColor=GREY)
RIGHT = style("right", alignment=TA_RIGHT)
BOLD = style("bold", fontName="Helvetica-Bold")
LEGAL = style("legal", fontName="Times-Roman", fontSize=10.5, leading=14.5, alignment=TA_JUSTIFY, spaceAfter=6)
CLAUSE = style("clause", fontName="Times-Bold", fontSize=11, leading=15, spaceBefore=7, spaceAfter=3)


class Signature(Flowable):
    """Handwriting-like strokes, different for every name. Without a name: an empty signing line."""

    def __init__(self, name: str = ""):
        super().__init__()
        self.name, self.width, self.height = name, 65 * mm, 16 * mm

    def draw(self) -> None:
        c = self.canv
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.5)
        c.line(0, 0, self.width, 0)
        if not self.name:
            return
        rnd = random.Random(self.name)
        c.setStrokeColor(colors.HexColor("#1B2A6B"))
        c.setLineWidth(1.3)
        x, y = 5 * mm, 5 * mm
        path = c.beginPath()
        path.moveTo(x, y)
        for i in range(len(self.name)):
            tall = (9 if i == 0 or self.name[i - 1] == " " else rnd.uniform(2, 5)) * mm
            step = rnd.uniform(2.6, 4.4) * mm
            path.curveTo(x + step * 0.2, y + tall, x + step * 1.1, y + tall * rnd.uniform(0.5, 1), x + step * 0.7, y - rnd.uniform(0, 1.5) * mm)
            path.curveTo(x + step * 0.6, y - 1.5 * mm, x + step, y - 1 * mm, x + step, y + rnd.uniform(-0.5, 1) * mm)
            x += step
        c.drawPath(path, stroke=1, fill=0)
        c.line(4 * mm, 3 * mm, x + 2 * mm, 4.5 * mm)


def build(path: Path, story: list, title: str, bar: str = "") -> None:
    def decorate(canvas, doc) -> None:
        canvas.saveState()
        if bar:
            canvas.setFillColor(colors.HexColor(bar))
            canvas.rect(0, A4[1] - 7 * mm, A4[0], 7 * mm, stroke=0, fill=1)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(20 * mm, 10 * mm, FOOTER)
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                      title=title, author="Synthetic data", subject=FOOTER, invariant=1).build(story, onFirstPage=decorate, onLaterPages=decorate)


def price_table(rows: list[list[str]], colour: str, unit_heading: str) -> Table:
    cells = [[Paragraph(f"<font color='white'><b>{h}</b></font>", BODY if i < 3 else RIGHT) for i, h in enumerate(["Item code", "Description", "Pack", unit_heading])]]
    cells += [[Paragraph(r[0], BODY), Paragraph(r[1], BODY), Paragraph(r[2], BODY), Paragraph(r[3], RIGHT)] for r in rows]
    return Table(cells, colWidths=[25 * mm, 82 * mm, 35 * mm, 28 * mm], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(colour)), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F5F7")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9CED3")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))


def price_list(doc: dict, shown: dict[str, str], seller: dict, buyer: dict) -> list:
    head = Table([[Paragraph(f"<font size='17' color='{seller['colour']}'><b>{shown['supplier']}</b></font>", style("logo", leading=21)),
                   Paragraph(f"{seller['address']}<br/>{seller['email']}", style("addr", fontSize=8, leading=11, alignment=TA_RIGHT, textColor=GREY))]], colWidths=[110 * mm, 60 * mm])
    facts = [("Price list no.", doc["number"]), ("Issued", shown["documentDate"]), ("Effective from", shown["effectiveDate"])]
    if "currency" in shown:
        facts.append(("Currency", shown["currency"]))
    block = Table([[Paragraph(k, SMALL), Paragraph(v, BOLD)] for k, v in facts], colWidths=[30 * mm, 60 * mm], hAlign="LEFT",
                  style=TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    unit = f"Unit price ({shown['currency']})" if "currency" in shown else "Unit price"
    story = [head, Spacer(1, 6 * mm), Paragraph(doc["heading"], style("h", fontName="Helvetica-Bold", fontSize=15, leading=19)),
             Paragraph(doc["range"], style("r", fontSize=10.5, textColor=GREY)), Spacer(1, 4 * mm), block, Spacer(1, 5 * mm),
             price_table(doc["items"], seller["colour"], unit), Spacer(1, 5 * mm), Paragraph(f"<b>{doc['held']}</b>", BODY),
             Paragraph("Prices are for full packs and do not include delivery or tax. Payment is due 30 days after the invoice date.", BODY)]
    if doc.get("note"):
        story += [Spacer(1, 3 * mm), Paragraph(doc["note"], BODY)]
    return story


def signing_block(party: str, person: dict, signed: bool, when: str) -> list:
    return [Paragraph(f"Signed for and on behalf of<br/><b>{party}</b>", style("sb", fontName="Times-Roman", fontSize=10.5, leading=14)), Spacer(1, 3 * mm),
            Signature(person["name"] if signed else ""), Spacer(1, 2 * mm),
            Paragraph(f"Name: {person['name']}<br/>Title: {person['title']}<br/>Date signed: {when if signed else ''}", style("sn", fontName="Times-Roman", fontSize=10, leading=14))]


def contract(doc: dict, shown: dict[str, str], seller: dict, buyer: dict) -> list:
    start = doc.get("effectivePrinted") or shown["effectiveDate"]
    centre = style("ct", fontName="Times-Bold", fontSize=17, leading=22, alignment=1)
    supplier, customer = f"<b>{shown['supplier']}</b>", f"<b>{buyer['name']}</b>"
    clauses = [
        ("Term", [f"This agreement takes effect on <b>{start}</b> (the effective date) and ends on <b>{shown['endDate']}</b> (the end date), unless it is ended earlier under clause 8."]),
        ("Supply", [f"The Supplier will supply {doc['goods']} (the goods) as the Customer orders them in writing.", "The Supplier will confirm each order within two working days and will tell the Customer at once if a delivery will be late."]),
        ("Prices", ["The prices of the goods are in the price schedule at the end of this agreement. They are fixed for the first twelve months." if doc.get("schedule")
                    else "The prices of the goods are agreed separately in writing and are not part of this agreement."]),
        ("Payment", ["The Supplier may invoice the Customer when the goods are delivered. The Customer will pay each correct invoice within 60 days of the invoice date.", f"The Supplier may charge a late fee of {doc['lateFee']}."]
         + ([f"The parties expect the total contract value to be {doc['totalValue']} over the whole term. This is an estimate and not a promise to buy."] if doc["totalValue"] else [])),
        ("Quality", ["The goods must match the Supplier's current technical sheets. The Customer may return goods that do not match within 30 days of delivery."]),
        ("Liability", [f"The liability of each party under this agreement is limited to {doc['liability']}. Nothing in this agreement limits liability that cannot be limited by law."]),
        ("Confidentiality", ["Each party will keep the other party's business information confidential during this agreement and for two years after it ends."]),
        ("Ending this agreement", ["Either party may end this agreement with 90 days' written notice. A party may end it at once if the other party breaks it and does not put this right within 30 days of being asked."]),
        ("General", ["Changes to this agreement are only valid in writing and signed by both parties. Neither party may transfer this agreement without the other party's consent."]),
    ]
    story = [Spacer(1, 4 * mm), Paragraph("Supply Agreement", centre), Paragraph(f"Agreement no. {doc['number']}", style("no", fontName="Times-Roman", fontSize=11, alignment=1)), Spacer(1, 7 * mm),
             Paragraph(f"This agreement is dated {shown['documentDate']} and is made between:", LEGAL),
             Paragraph(f"(1) {supplier}, {seller['address']} (the Supplier); and", LEGAL), Paragraph(f"(2) {customer}, {buyer['address']} (the Customer).", LEGAL)]
    for number, (title, paragraphs) in enumerate(clauses, start=1):
        first = [Paragraph(f"{number}. {title}", CLAUSE), Paragraph(f"{number}.1 {paragraphs[0]}", LEGAL)]
        story.append(KeepTogether(first))
        story += [Paragraph(f"{number}.{i} {p}", LEGAL) for i, p in enumerate(paragraphs[1:], start=2)]
    sign = Table([[signing_block(shown["supplier"], doc["supplierSign"], "supplier" in doc["signed"], doc["signedDate"]),
                   signing_block(buyer["name"], doc["buyerSign"], "buyer" in doc["signed"], doc["signedDate"])]], colWidths=[85 * mm, 85 * mm], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(KeepTogether([Spacer(1, 9 * mm), sign]))
    if doc.get("schedule"):
        story += [PageBreak(), Paragraph("Schedule 1: price schedule", CLAUSE), Spacer(1, 3 * mm), price_table(doc["schedule"], "#444444", f"Unit price ({shown['currency']})"),
                  Spacer(1, 4 * mm), Paragraph("A discount of 4% applies to orders of 50 sheets or more.", LEGAL)]
    return story


def technical_sheet(doc: dict, shown: dict[str, str], seller: dict, buyer: dict) -> list:
    colour = colors.HexColor(seller["colour"])
    head = Table([[Paragraph(f"<font color='white' size='14'><b>{shown['supplier']}</b></font>", style("th", leading=18)), Paragraph("<font color='white'>TECHNICAL SHEET</font>", RIGHT)]],
                 colWidths=[105 * mm, 65 * mm], style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), colour), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
    facts = [("Stock number", shown.get("stockNumber")), ("Revision", shown.get("revision")), ("Issue date", shown["documentDate"])]
    facts = [(k, v) for k, v in facts if v]
    strip = Table([[Paragraph(k, SMALL) for k, _ in facts], [Paragraph(v, BOLD) for _, v in facts]], colWidths=[170 / len(facts) * mm] * len(facts),
                  style=TableStyle([("BOX", (0, 0), (-1, -1), 0.6, colour), ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C9CED3")), ("LINEBELOW", (0, 0), (-1, 0), 0.3, colors.white)]))
    specs = Table([[Paragraph(k, BOLD), Paragraph(v, BODY)] for k, v in doc["specs"]], colWidths=[60 * mm, 110 * mm],
                  style=TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C9CED3")), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F5F7"))]))
    heading = style("tsh", fontName="Helvetica-Bold", fontSize=11, leading=15, spaceBefore=12, spaceAfter=4, textColor=colour)
    return [head, Spacer(1, 6 * mm), Paragraph(doc["product"], style("tp", fontName="Helvetica-Bold", fontSize=15, leading=19)), Spacer(1, 4 * mm), strip,
            Paragraph("Specification", heading), specs, Paragraph("Testing", heading), Paragraph(f"Tested to {doc['standard']}. The test report is available on request.", BODY),
            Paragraph("Use", heading), Paragraph(doc["use"], BODY), Paragraph("Storage", heading), Paragraph("Keep dry and at room temperature, in the original packaging.", BODY),
            Spacer(1, 10 * mm), Paragraph(f"{seller['address']} | {seller['email']}", SMALL)]


def letter(doc: dict, shown: dict[str, str], seller: dict, buyer: dict) -> list:
    return [Paragraph(f"<font size='15' color='{seller['colour']}'><b>{shown['supplier']}</b></font>", style("ll", leading=19)), Paragraph(f"{seller['address']} | {seller['email']}", SMALL), Spacer(1, 14 * mm),
            Paragraph(f"{buyer['name']}<br/>{buyer['address']}", BODY), Spacer(1, 8 * mm), Paragraph(shown["documentDate"], BODY), Spacer(1, 8 * mm), Paragraph(f"<b>{doc['subject']}</b>", BODY), Spacer(1, 4 * mm),
            *[Paragraph(p, style("lp", spaceAfter=8)) for p in doc["paragraphs"]], Spacer(1, 4 * mm), Paragraph("Kind regards,", BODY), Spacer(1, 2 * mm), Signature(doc["signer"]["name"]), Spacer(1, 2 * mm),
            Paragraph(f"{doc['signer']['name']}<br/>{doc['signer']['title']}", BODY)]


LAYOUTS = {"price_list": price_list, "contract": contract, "technical_sheet": technical_sheet, "letter": letter}


def make_scan(path: Path, seed: int = 7, dpi: int = 120) -> None:
    """Replace the PDF with a tilted, slightly blurred and noisy picture of itself, without any text inside."""
    pdf = pypdfium2.PdfDocument(path)
    rnd, pages = random.Random(seed), []
    for page in pdf:
        image = page.render(scale=dpi / 72).to_pil().convert("L")
        image = image.rotate(rnd.uniform(0.6, 1.1), resample=Image.BICUBIC, expand=True, fillcolor=240).filter(ImageFilter.GaussianBlur(0.6))
        px = image.load()
        for _ in range(image.width * image.height // 12):
            x, y = rnd.randrange(image.width), rnd.randrange(image.height)
            px[x, y] = max(0, min(255, px[x, y] + rnd.randint(-45, 45)))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=45)
        pages.append(Image.open(io.BytesIO(buffer.getvalue())))
    pdf.close()
    fixed = date(2027, 2, 22).timetuple()
    pages[0].save(path, "PDF", save_all=True, append_images=pages[1:], resolution=dpi, creationDate=fixed, modDate=fixed)


def write_expected(cases: list[dict], out_dir: Path) -> None:
    columns = ["case", "file", "phase", "docType", "containsPrices", "targetLibrary", "missing", "unclear", "supplied", "aiRule", "review", "finalLibrary", "finalStatus"]
    with open(out_dir / "expected.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns + FIELDS)
        for case in cases:
            e = case["expected"]
            supplied = ";".join(f"{k}={v}" for k, v in e["supplied"].items())
            writer.writerow([case["case"], case["file"], case["phase"], e["docType"], str(e["containsPrices"]).lower(), e["targetLibrary"], ";".join(e["missing"]), ";".join(e["unclear"]),
                             supplied, e["aiRule"], e["review"], e["finalLibrary"], e["finalStatus"], *[e["fields"].get(field, "") for field in FIELDS]])


def generate(out_dir: Path = OUT_DIR) -> list[Path]:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    printed_as = {alias: name for name, s in data["suppliers"].items() for alias in s.get("printedAs", {}).values()}
    files = []
    for case in data["cases"]:
        path = Path(out_dir) / case["file"]
        path.parent.mkdir(parents=True, exist_ok=True)
        doc, fields = case["document"], case["expected"]["fields"]
        shown = {k: printed_date(date.fromisoformat(v), case["expected"]["docType"]) if k in DATE_FIELDS else v for k, v in fields.items()}
        seller = data["suppliers"][printed_as.get(shown["supplier"], shown["supplier"])]
        story = LAYOUTS[case["layout"]](doc, shown, seller, data["buyer"])
        build(path, story, Path(case["file"]).stem, seller["colour"] if case["layout"] == "price_list" else "")
        if doc.get("scan"):
            make_scan(path)
        files.append(path)
    write_expected(data["cases"], Path(out_dir))
    return files


if __name__ == "__main__":
    for made in generate():
        print(made.relative_to(ROOT).as_posix())
