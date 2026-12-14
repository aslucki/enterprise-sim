"""PDF documents as suppliers send them: each supplier has one of a few layouts and its own way with figures."""

import io
import zlib
from dataclasses import dataclass, field
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MONTHS = "January February March April May June July August September October November December".split()


def format_date(day: date, style: str) -> str:
    month = MONTHS[day.month - 1]
    match style:
        case "dotted":
            return f"{day:%d.%m.%Y}"
        case "iso":
            return day.isoformat()
        case "us":
            return f"{month} {day.day}, {day.year}"
        case "week":
            return f"{day:%A} {day.day} {month} (week {day.isocalendar().week})"
        case "short":
            return f"{day.day} {month[:3]} {day.year}"
        case _:
            return f"{day.day} {month} {day.year}"


def format_number(value: float, style: str, decimals: int = 0) -> str:
    text = f"{value:,.{decimals}f}"
    if style == "de":
        return text.translate(str.maketrans(",.", ".,"))
    if style == "space":
        return text.replace(",", " ").replace(".", ",")
    return text


@dataclass
class Line:
    code: str  # our item code
    name: str
    qty: float
    unit: str
    price: float | None = None
    amount: float | None = None


@dataclass
class Document:
    """What a supplier's paper says; `kind` is its title."""

    kind: str
    number: str
    day: date
    supplier: str
    country: str
    buyer: str
    order: str
    lines: list[Line]
    facts: list[tuple[str, str]] = field(default_factory=list)  # label and value, such as the delivery date
    totals: list[tuple[str, str]] = field(default_factory=list)
    note: str = ""
    department: str = "Purchasing"  # whom it is addressed to


# What the columns are called, and the order they come in.
LAYOUTS = {
    "classic": ("Helvetica", ["item", "qty", "unit", "price", "amount"],
                {"item": "Item", "qty": "Quantity", "unit": "Unit", "price": "Unit price", "amount": "Amount"}),
    "letterhead": ("Times-Roman", ["code", "item", "qty", "unit", "price", "amount"],
                   {"code": "Your code", "item": "Description", "qty": "Qty", "unit": "UoM", "price": "Price",
                    "amount": "Net value"}),
    "dense": ("Courier", ["position", "article", "item", "qty", "unit", "price", "amount"],
              {"position": "POS", "article": "ART.NO", "item": "DESCRIPTION", "qty": "QTY", "unit": "UN",
               "price": "PRICE", "amount": "VALUE"}),
    "reference": ("Helvetica", ["position", "qty", "unit", "item", "article", "price", "amount"],
                  {"position": "Pos.", "qty": "Quantity", "unit": "Unit", "item": "Material",
                   "article": "Our material no.", "price": "Price/unit", "amount": "Total"}),
}  # fmt: skip


def render(document: Document, layout: str, numbers: str, dates: str) -> bytes:
    font, columns, labels = LAYOUTS[layout]
    bold = {"Helvetica": "Helvetica-Bold", "Times-Roman": "Times-Bold", "Courier": "Courier-Bold"}[font]
    size = 8 if layout == "dense" else 10
    text = ParagraphStyle("text", fontName=font, fontSize=size, leading=size * 1.35)
    title = ParagraphStyle(
        "title", fontName=bold, fontSize=16, leading=20, alignment=2 if layout == "letterhead" else 0
    )
    if not any(line.price is not None for line in document.lines):
        columns = [c for c in columns if c not in ("price", "amount")]

    def cell(column: str, position: int, line: Line) -> str:
        match column:
            case "position":
                return str(position * 10)
            case "article":
                return f"{document.supplier[:3].upper()}-{zlib.crc32(line.code.encode()) % 100000:05d}"
            case "code":
                return line.code
            case "item":
                return line.name
            case "qty":
                return format_number(line.qty, numbers)
            case "unit":
                return line.unit
            case "price":
                return format_number(line.price, numbers, 4)
            case _:
                return format_number(line.amount, numbers, 2)

    sender = Paragraph(f"<b>{document.supplier}</b><br/>{document.country}", text)
    head = [Paragraph(f"{document.kind} {document.number}", title)]
    head = [*head, sender] if layout == "letterhead" else [sender, Spacer(1, 10), *head]
    facts = [("Date", format_date(document.day, dates)), ("Your order", document.order), *document.facts]
    story = [*head, Spacer(1, 10), Paragraph(f"To: {document.buyer}, {document.department}", text), Spacer(1, 8)]
    if layout == "reference":
        story.append(Table([[label for label, _ in facts], [value for _, value in facts]], hAlign="LEFT",
                           style=[("FONT", (0, 0), (-1, 0), bold, 8), ("FONT", (0, 1), (-1, 1), font, 9),
                                  ("BOX", (0, 0), (-1, -1), 0.5, colors.black)]))  # fmt: skip
    else:
        story += [Paragraph(f"{label}: {value}", text) for label, value in facts]
    rows = [[labels[c] for c in columns]]
    rows += [[cell(c, position, line) for c in columns] for position, line in enumerate(document.lines, 1)]
    lines = [("FONT", (0, 0), (-1, 0), bold, size), ("FONT", (0, 1), (-1, -1), font, size),
             ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black)]  # fmt: skip
    if layout == "classic":
        lines.append(("GRID", (0, 0), (-1, -1), 0.4, colors.grey))
    story += [Spacer(1, 12), Table(rows, style=TableStyle(lines), repeatRows=1), Spacer(1, 10)]
    if document.totals:
        right = [("FONT", (0, 0), (-1, -1), font, size), ("ALIGN", (1, 0), (1, -1), "RIGHT")]
        story.append(Table([list(row) for row in document.totals], hAlign="RIGHT", style=right))
    if document.note:
        story += [Spacer(1, 12), Paragraph(document.note, text)]
    buffer = io.BytesIO()
    # `invariant` keeps the file the same for the same content.
    SimpleDocTemplate(buffer, pagesize=A4, title=f"{document.kind} {document.number}", invariant=1).build(story)
    return buffer.getvalue()
