"""Memoria de cálculo en PDF (secciones 1–27) a partir de la instantánea del escenario.

Las tablas no se recortan: los anchos de columna son proporcionales al contenido, el texto se
reparte en varias líneas, el encabezado se repite en cada página, las tablas anchas pasan a una
página horizontal y, si aun así no caben, se dividen en grupos de columnas que repiten la columna
identificadora. Las secciones de módulos no ejecutados se declaran como tales; no se rellenan.
"""
from __future__ import annotations

import base64
import io
import math
from html import escape

from reportlab.graphics.shapes import Drawing, Line, PolyLine, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, Image, NextPageTemplate, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)

PETROL = colors.HexColor("#173B4D")
TURQUOISE = colors.HexColor("#137E92")
LIGHT = colors.HexColor("#EAF4F7")
GREY = colors.HexColor("#F2F5F7")
MUTED = colors.HexColor("#455D66")
RULE = colors.HexColor("#C9D6DC")
TEXT = colors.HexColor("#1E2B30")
RAMP = ["#D5F3FF", "#9ADCF5", "#4DB7E5", "#238CC7", "#125A96", "#062C54"]

MARGIN = 16 * mm
PORTRAIT_W = A4[0] - 2 * MARGIN
LANDSCAPE_W = landscape(A4)[0] - 2 * MARGIN
CELL_FONT, CELL_SIZE, PAD = "Helvetica", 7.6, 3.2
MOISTURE = {"dry": "seca (AMC I)", "normal": "normal (AMC II)", "wet": "húmeda (AMC III)"}


# --------------------------------------------------------------------------------------------
def num(value, digits=3):
    """Número con coma decimal y espacio de miles; None → «—»."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, int):
        return f"{value:,}".replace(",", " ")
    if isinstance(value, float):
        if not math.isfinite(value):
            return "—"
        if value != 0 and (abs(value) < 10 ** -digits or abs(value) >= 1e9):
            return f"{value:.3e}".replace(".", ",")
        return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")
    return str(value)


def _styles():
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=9.2, leading=13, textColor=TEXT, alignment=TA_LEFT,
                          spaceAfter=4)
    return {
        "body": body,
        "cover": ParagraphStyle("cover", parent=body, fontName="Helvetica-Bold", fontSize=24, leading=29, textColor=PETROL),
        "coversub": ParagraphStyle("coversub", parent=body, fontSize=12, leading=16, textColor=MUTED),
        "h1": ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=PETROL,
                             spaceBefore=10, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=10.2, leading=14, textColor=TURQUOISE,
                             spaceBefore=6, spaceAfter=3),
        "small": ParagraphStyle("small", parent=body, fontSize=7.8, leading=10.5, textColor=MUTED),
        "cell": ParagraphStyle("cell", parent=body, fontSize=CELL_SIZE, leading=9.6, spaceAfter=0),
        "cellr": ParagraphStyle("cellr", parent=body, fontSize=CELL_SIZE, leading=9.6, spaceAfter=0, alignment=2),
        "head": ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=CELL_SIZE, leading=9.6,
                               textColor=colors.white, spaceAfter=0, alignment=TA_CENTER),
        "eq": ParagraphStyle("eq", parent=body, fontName="Courier", fontSize=8.6, leading=12, leftIndent=8,
                             backColor=GREY, borderPadding=(4, 6, 4, 6), spaceBefore=3, spaceAfter=7),
        "status": ParagraphStyle("status", parent=body, textColor=MUTED, backColor=LIGHT, borderPadding=(5, 7, 5, 7),
                                 spaceBefore=4, spaceAfter=8),
    }


S = _styles()


# Helvetica y Courier no tienen subíndices Unicode ni el macrón combinante: se dibujan con <sub>.
_SUBSCRIPTS = {"P̄": "P<sub>m</sub>", "ᵢ": "<sub>i</sub>", "ⱼ": "<sub>j</sub>", "ₙ": "<sub>n</sub>",
               "ₘ": "<sub>m</sub>", "₋": "<sub>-</sub>", "₊": "<sub>+</sub>", "₁": "<sub>1</sub>"}
_PLAIN = {"P̄": "Pm", "ᵢ": "i", "ⱼ": "j", "ₙ": "n", "ₘ": "m", "₋": "-", "₊": "+", "₁": "1"}


def sub(markup: str) -> str:
    for char, replacement in _SUBSCRIPTS.items():
        markup = markup.replace(char, replacement)
    return markup


def plain(text: str) -> str:
    for char, replacement in _PLAIN.items():
        text = text.replace(char, replacement)
    return text


def P(text, style="body"):
    return Paragraph(sub(text), S[style])


def _cell_text(value, digits):
    return escape(num(value, digits)) if not isinstance(value, str) else escape(value)


def _natural(text: str, bold=False) -> tuple[float, float]:
    """(ancho de la palabra más larga, ancho del texto en una línea) en puntos."""
    font = "Helvetica-Bold" if bold else CELL_FONT
    text = plain(text).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    words = text.split() or [""]
    # +3 pt de holgura: con el ancho exacto ReportLab parte la palabra por redondeo.
    return (max(stringWidth(w, font, CELL_SIZE) for w in words) + 2 * PAD + 3,
            stringWidth(text, font, CELL_SIZE) + 2 * PAD + 3)


def _widths(headers, rows, available):
    """Anchos proporcionales: mínimo = palabra más larga; el sobrante se reparte según el texto completo."""
    columns = len(headers)
    minimum, natural = [0.0] * columns, [0.0] * columns
    for c in range(columns):
        texts = [(str(headers[c]), True)] + [(r[c], False) for r in rows]
        for text, bold in texts:
            word, full = _natural(text, bold)
            minimum[c] = max(minimum[c], min(word, 70 * mm), 11 * mm)
            natural[c] = max(natural[c], min(full, 95 * mm))
    return minimum, natural


def _fit(minimum, natural, available):
    total_min = sum(minimum)
    widths = list(minimum)
    spare = available - total_min
    extra = [max(0.0, n - m) for n, m in zip(natural, minimum)]
    if spare > 0 and sum(extra) > 0:
        grow = min(1.0, spare / sum(extra))
        widths = [m + e * grow for m, e in zip(minimum, extra)]
    used = sum(widths)
    if used < available and sum(natural) >= available * 0.6:
        widths = [w * available / used for w in widths]
    return widths


def table(headers, rows, *, digits=3, id_columns=1, numeric_right=True, available=None, note=None,
          total_row=False) -> list:
    """Devuelve flowables. Si no cabe en vertical pasa a horizontal; si tampoco, divide columnas."""
    text_rows = [[_cell_text(v, digits) for v in r] for r in rows]
    numeric = [all(isinstance(r[c], (int, float)) or r[c] is None for r in rows) and rows for c in range(len(headers))]
    minimum, natural = _widths(headers, text_rows, available)
    flow: list = []
    orientation = "portrait"
    width = available or PORTRAIT_W
    if available is None and sum(minimum) > PORTRAIT_W:
        orientation, width = "landscape", LANDSCAPE_W
    groups = [list(range(len(headers)))]
    if sum(minimum) > width:  # dividir en grupos que repiten las columnas identificadoras
        ids = list(range(min(id_columns, len(headers))))
        base = sum(minimum[c] for c in ids)
        groups, current, used = [], list(ids), base
        for c in range(len(ids), len(headers)):
            if used + minimum[c] > width and len(current) > len(ids):
                groups.append(current)
                current, used = list(ids), base
            current.append(c)
            used += minimum[c]
        groups.append(current)
    for g, columns in enumerate(groups):
        widths = _fit([minimum[c] for c in columns], [natural[c] for c in columns], width)
        data = [[Paragraph(sub(escape(str(headers[c]))), S["head"]) for c in columns]]
        for r in text_rows:
            data.append([Paragraph(sub(r[c]), S["cellr" if numeric_right and numeric[c] else "cell"]) for c in columns])
        t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT", splitByRow=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), TURQUOISE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [LIGHT, colors.white]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.3, RULE),
            ("BOX", (0, 0), (-1, -1), 0.4, RULE),
            ("TOPPADDING", (0, 0), (-1, -1), 2.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.4),
            ("LEFTPADDING", (0, 0), (-1, -1), PAD), ("RIGHTPADDING", (0, 0), (-1, -1), PAD),
        ]
        if total_row:
            style += [("BACKGROUND", (0, -1), (-1, -1), GREY), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                      ("LINEABOVE", (0, -1), (-1, -1), 0.8, PETROL)]
        t.setStyle(TableStyle(style))
        if len(groups) > 1:
            flow.append(P(f"Columnas, parte {g + 1} de {len(groups)} (la primera columna se repite).", "small"))
        flow += [t, Spacer(1, 5)]
    if note:
        flow.append(P(note, "small"))
    if orientation == "landscape":
        return [("landscape", flow)]
    return flow


def kv(rows, digits=4):
    """Tabla parámetro / símbolo / valor / unidad / fuente."""
    return table(["Parámetro", "Símbolo", "Valor", "Unidad", "Fuente o ecuación"],
                 [[a, b, c, d, e] for a, b, c, d, e in rows], digits=digits)


def equation(general: str, substituted: str | None = None, result: str | None = None):
    text = escape(general)
    if substituted:
        text += "<br/>&nbsp;&nbsp;= " + escape(substituted)
    if result:
        text += "<br/>&nbsp;&nbsp;= <b>" + escape(result) + "</b>"
    return P(text, "eq")


def not_executed(reason: str):
    return P(f"<b>Módulo no ejecutado.</b> {escape(reason or 'Sin datos para este módulo.')} "
             "No se incluyen valores de sustitución.", "status")


# --------------------------------------------------------------------------------------------
def _axes(width, height, left, bottom, right, top, x_max, y_max, x_label, y_label, x_ticks=6, y_ticks=4, y_digits=2):
    d = Drawing(width, height)

    def x(v):
        return left + v / x_max * (width - left - right)

    def y(v):
        return bottom + v / y_max * (height - bottom - top)

    for k in range(y_ticks + 1):
        v = y_max * k / y_ticks
        d.add(Line(left, y(v), width - right, y(v), strokeColor=RULE, strokeWidth=0.3))
        d.add(String(left - 2, y(v) - 2.5, num(v, y_digits), fontName="Helvetica", fontSize=6.3, fillColor=MUTED,
                     textAnchor="end"))
    for k in range(x_ticks + 1):
        v = x_max * k / x_ticks
        d.add(String(x(v), bottom - 8, num(v, 0 if x_max >= 20 else 1), fontName="Helvetica", fontSize=6.3,
                     fillColor=MUTED, textAnchor="middle"))
    d.add(Line(left, bottom, width - right, bottom, strokeColor=TEXT, strokeWidth=0.6))
    d.add(Line(left, bottom, left, height - top, strokeColor=TEXT, strokeWidth=0.6))
    d.add(String(width - right, 1, x_label, fontName="Helvetica", fontSize=6.8, fillColor=MUTED, textAnchor="end"))
    d.add(String(2, height - top + 3, y_label, fontName="Helvetica", fontSize=6.8, fillColor=MUTED))
    return d, x, y


def line_chart(series: list[tuple[str, list, list, colors.Color]], x_label, y_label, width=PORTRAIT_W, height=62 * mm,
               dashed=None):
    xs = [v for _, xv, _, _ in series for v in xv] or [1]
    ys = [v for _, _, yv, _ in series for v in yv] or [1]
    x_max, y_max = max(max(xs), 1e-9), max(max(ys), 1e-9) * 1.12
    d, x, y = _axes(width, height, 16 * mm, 10 * mm, 6 * mm, 8 * mm, x_max, y_max, x_label, y_label)
    legend_x = 20 * mm
    for name, xv, yv, color in series:
        points = [c for a, b in zip(xv, yv) for c in (x(a), y(b))]
        if len(points) >= 4:
            d.add(PolyLine(points, strokeColor=color, strokeWidth=1.3))
        d.add(Rect(legend_x, height - 6, 8, 3, fillColor=color, strokeColor=None))
        d.add(String(legend_x + 11, height - 7, name, fontName="Helvetica", fontSize=6.6, fillColor=TEXT))
        legend_x += stringWidth(name, "Helvetica", 6.6) + 24
    for name, value, color in dashed or []:
        d.add(Line(x(0), y(value), x(x_max), y(value), strokeColor=color, strokeWidth=0.9, strokeDashArray=[4, 3]))
        d.add(String(x(x_max), y(value) + 3, f"{name} {num(value, 3)}", fontName="Helvetica-Bold", fontSize=6.6,
                     fillColor=color, textAnchor="end"))
    return d


def bar_chart(labels, groups: list[tuple[str, list, colors.Color]], y_label, width=PORTRAIT_W, height=58 * mm,
              bar_colors=None):
    values = [v for _, vals, _ in groups for v in vals if v is not None] or [1]
    y_max = max(max(values), 1e-9) * 1.15
    left, bottom, right, top = 18 * mm, 14 * mm, 4 * mm, 9 * mm
    d = Drawing(width, height)
    plot_w = width - left - right

    def y(v):
        return bottom + v / y_max * (height - bottom - top)

    for k in range(5):
        v = y_max * k / 4
        d.add(Line(left, y(v), width - right, y(v), strokeColor=RULE, strokeWidth=0.3))
        d.add(String(left - 2, y(v) - 2.5, num(v, 1 if y_max < 100 else 0), fontName="Helvetica", fontSize=6.3,
                     fillColor=MUTED, textAnchor="end"))
    slot = plot_w / max(1, len(labels))
    bar = slot * 0.7 / max(1, len(groups))
    for i, label in enumerate(labels):
        for g, (_, vals, color) in enumerate(groups):
            v = vals[i] or 0
            fill = colors.HexColor(bar_colors[i]) if bar_colors else color
            x0 = left + i * slot + slot * 0.15 + g * bar
            d.add(Rect(x0, bottom, bar * 0.92, y(v) - bottom, fillColor=fill, strokeColor=None))
            d.add(String(x0 + bar * 0.46, y(v) + 2, num(v, 2 if v < 100 else 0), fontName="Helvetica", fontSize=5.8,
                         fillColor=TEXT, textAnchor="middle"))
        text = label if len(label) <= 22 else label[:21] + "…"
        d.add(String(left + (i + 0.5) * slot, bottom - 8, text, fontName="Helvetica", fontSize=6.2, fillColor=TEXT,
                     textAnchor="middle"))
    d.add(Line(left, bottom, width - right, bottom, strokeColor=TEXT, strokeWidth=0.6))
    d.add(String(2, height - top + 3, y_label, fontName="Helvetica", fontSize=6.8, fillColor=MUTED))
    legend_x = left + 4
    if len(groups) > 1:
        for name, _, color in groups:
            d.add(Rect(legend_x, height - 6, 8, 3, fillColor=color, strokeColor=None))
            d.add(String(legend_x + 11, height - 7, name, fontName="Helvetica", fontSize=6.6, fillColor=TEXT))
            legend_x += stringWidth(name, "Helvetica", 6.6) + 24
    return d


def hyetograph_hydrograph(flood: dict, rational_peak: float, dt: float, width=PORTRAIT_W, height=82 * mm):
    """Hietograma invertido (lluvia y exceso) sobre el hidrograma de convolución."""
    left, right, top, bottom, band = 16 * mm, 12 * mm, 4 * mm, 10 * mm, 22 * mm
    times, flow, rain, excess = flood["times_min"], flood["flow_m3_s"], flood["rain_mm"], flood["excess_mm"]
    t_end = max(times[-1], 1)
    q_max = max(max(flow), rational_peak or 0, 1e-6) * 1.15
    r_max = max(max(rain), 1e-6)
    q_top = height - top - band - 6 * mm
    d = Drawing(width, height)

    def x(t):
        return left + t / t_end * (width - left - right)

    def y(q):
        return bottom + q / q_max * (q_top - bottom)

    def yr(r):
        return height - top - r / r_max * band

    d.add(Line(left, height - top, width - right, height - top, strokeColor=TEXT, strokeWidth=0.5))
    for i, r in enumerate(rain):
        x0, x1 = x(i * dt), x((i + 1) * dt)
        d.add(Polygon([x0, height - top, x1, height - top, x1, yr(r), x0, yr(r)], fillColor=colors.HexColor("#9ADCF5"),
                      strokeColor=None))
        e = excess[i] if i < len(excess) else 0
        d.add(Polygon([x0, height - top, x1, height - top, x1, yr(e), x0, yr(e)], fillColor=colors.HexColor("#238CC7"),
                      strokeColor=None))
    d.add(String(width - right + 2, yr(r_max) - 2, f"{num(r_max, 1)} mm", fontName="Helvetica", fontSize=6.3, fillColor=MUTED))
    for k in range(5):
        q = q_max * k / 4
        d.add(Line(left, y(q), width - right, y(q), strokeColor=RULE, strokeWidth=0.3))
        d.add(String(left - 2, y(q) - 2.5, num(q, 2), fontName="Helvetica", fontSize=6.3, fillColor=MUTED, textAnchor="end"))
    for k in range(7):
        t = t_end * k / 6
        d.add(String(x(t), bottom - 8, num(t, 0), fontName="Helvetica", fontSize=6.3, fillColor=MUTED, textAnchor="middle"))
    points = [c for t, q in zip(times, flow) for c in (x(t), y(q))]
    d.add(Polygon(points + [x(times[-1]), y(0), x(times[0]), y(0)], fillColor=LIGHT, strokeColor=None))
    d.add(PolyLine(points, strokeColor=PETROL, strokeWidth=1.4))
    if rational_peak:
        d.add(Line(left, y(rational_peak), width - right, y(rational_peak), strokeColor=TURQUOISE, strokeWidth=0.9,
                   strokeDashArray=[4, 3]))
        d.add(String(width - right, y(rational_peak) + 3, f"Racional {num(rational_peak, 3)} m³/s",
                     fontName="Helvetica-Bold", fontSize=6.8, fillColor=TURQUOISE, textAnchor="end"))
    d.add(String(x(flood["time_to_peak_min"]) + 4, y(flood["peak_m3_s"]) + 3,
                 f"Qp = {num(flood['peak_m3_s'], 3)} m³/s a {num(flood['time_to_peak_min'], 0)} min",
                 fontName="Helvetica-Bold", fontSize=6.8, fillColor=PETROL))
    d.add(Line(left, bottom, width - right, bottom, strokeColor=TEXT, strokeWidth=0.6))
    d.add(Line(left, bottom, left, q_top, strokeColor=TEXT, strokeWidth=0.6))
    d.add(String(width - right, 1, "tiempo (min)", fontName="Helvetica", fontSize=6.8, fillColor=MUTED, textAnchor="end"))
    d.add(String(2, q_top + 2, "Q (m³/s)", fontName="Helvetica", fontSize=6.8, fillColor=MUTED))
    return d


def ramp_legend(scale: dict, width=PORTRAIT_W, height=20 * mm):
    d = Drawing(width, height)
    n = len(scale["colores"])
    box = (width - 20 * mm) / n
    for k, color in enumerate(scale["colores"]):
        d.add(Rect(10 * mm + k * box, 9 * mm, box, 5 * mm, fillColor=colors.HexColor(color), strokeColor=None))
        cls = scale["clases"][k]
        d.add(String(10 * mm + (k + 0.5) * box, 5.5 * mm, cls["clase"], fontName="Helvetica-Bold", fontSize=6.4,
                     fillColor=TEXT, textAnchor="middle"))
        d.add(String(10 * mm + k * box, 15.5 * mm, num(cls["desde"], 4), fontName="Helvetica", fontSize=6,
                     fillColor=MUTED, textAnchor="middle"))
    d.add(String(width - 10 * mm, 15.5 * mm, num(scale["maximo"], 3), fontName="Helvetica", fontSize=6,
                 fillColor=MUTED, textAnchor="middle"))
    d.add(String(10 * mm, 1, f"{scale['variable']} ({scale['unidad']}) · {scale['normalizacion']}", fontName="Helvetica",
                 fontSize=6.4, fillColor=MUTED))
    return d


def data_image(url: str, max_width=PORTRAIT_W, max_height=110 * mm):
    raw = base64.b64decode(url.split(",", 1)[1])
    from reportlab.lib.utils import ImageReader
    reader = ImageReader(io.BytesIO(raw))
    w, h = reader.getSize()
    scale = min(max_width / w, max_height / h)
    return Image(io.BytesIO(raw), width=w * scale, height=h * scale)


# --------------------------------------------------------------------------------------------
class _NumberedCanvas(pdfcanvas.Canvas):
    """Lienzo que conoce el total de páginas para escribir «página N de M»."""

    def __init__(self, *args, meta=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []
        self._meta = meta or {}

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._decorate(total)
            super().showPage()
        super().save()

    def _decorate(self, total):
        width, height = self._pagesize
        page = self._pageNumber
        self.saveState()
        if page > 1:
            self.setFillColor(PETROL)
            self.rect(0, height - 7 * mm, width, 7 * mm, stroke=0, fill=1)
            self.setFillColor(TURQUOISE)
            self.rect(0, height - 8.2 * mm, width, 1.2 * mm, stroke=0, fill=1)
            self.setFillColor(colors.white)
            self.setFont("Helvetica-Bold", 7.5)
            self.drawString(MARGIN, height - 4.8 * mm, "HYDROLAB · HYDROPAMPLONA AI — MEMORIA DE CÁLCULO HIDROLÓGICO")
            self.setFont("Helvetica", 7.5)
            self.drawRightString(width - MARGIN, height - 4.8 * mm, f"Escenario {self._meta.get('id', '')}")
        self.setStrokeColor(RULE)
        self.line(MARGIN, 12.5 * mm, width - MARGIN, 12.5 * mm)
        self.setFont("Helvetica", 7)
        self.setFillColor(MUTED)
        commit = (self._meta.get("commit") or "local")[:7]
        self.drawString(MARGIN, 9 * mm, f"Versión {self._meta.get('version') or '—'} ({commit}) · generado {self._meta.get('generado', '')}")
        self.drawRightString(width - MARGIN, 9 * mm, f"Página {page} de {total}")
        self.restoreState()


def _document(buffer, meta):
    doc = BaseDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=14 * mm,
                          bottomMargin=17 * mm, title=meta["titulo"], author="HydroLab · HydroPamplona AI",
                          subject=f"Escenario {meta['id']}", creator="HydroPamplona AI")
    portrait_frame = Frame(MARGIN, 17 * mm, PORTRAIT_W, A4[1] - 31 * mm, id="p", leftPadding=0, rightPadding=0)
    lw, lh = landscape(A4)
    landscape_frame = Frame(MARGIN, 17 * mm, LANDSCAPE_W, lh - 31 * mm, id="l", leftPadding=0, rightPadding=0)
    doc.addPageTemplates([PageTemplate("portrait", [portrait_frame], pagesize=A4),
                          PageTemplate("landscape", [landscape_frame], pagesize=landscape(A4))])
    return doc


def _flatten(story: list) -> list:
    """Convierte los bloques («landscape», flowables) en saltos de página con plantilla horizontal."""
    out, mode = [], "portrait"
    for item in story:
        if isinstance(item, tuple) and item and item[0] == "landscape":
            if mode != "landscape":
                out += [NextPageTemplate("landscape"), PageBreak()]
                mode = "landscape"
            out += item[1]
        else:
            if mode == "landscape":
                out += [NextPageTemplate("portrait"), PageBreak()]
                mode = "portrait"
            out.append(item)
    return out


# --------------------------------------------------------------------------------------------
def build_report(snapshot: dict) -> bytes:
    meta, modules, entries = snapshot["meta"], snapshot["modulos"], snapshot["entradas"]
    rational, scs = snapshot["escorrentia"]["rational"], snapshot["escorrentia"]["scs_cn"]
    comp = snapshot.get("composicion") or {}
    flood, rain = snapshot.get("crecida"), snapshot.get("precipitacion")
    stations = snapshot.get("estaciones") or {}
    catchment, simulation = snapshot.get("cuenca"), snapshot.get("simulacion")
    images = snapshot.get("imagenes") or {}
    area, p, i = entries["area_km2"], entries["precipitation_mm"], entries["intensity_mm_h"]
    d_min, tc = entries.get("duration_minutes"), entries.get("concentration_minutes")
    story: list = []
    counter = [0]

    def section(title):
        counter[0] += 1
        story.append(CondPageBreak(78 * mm))
        story.append(P(f"{counter[0]}. {escape(title)}", "h1"))

    def reason(key):
        return modules.get(key, {}).get("motivo", "")

    def executed(key):
        return modules.get(key, {}).get("estado") == "calculado"

    # 1. Portada ------------------------------------------------------------------------------
    counter[0] = 1
    story += [Spacer(1, 30 * mm), P("HYDROLAB · HYDROPAMPLONA AI", "h2"), P(escape(meta["titulo"]), "cover"),
              Spacer(1, 4 * mm), P(escape(meta["ubicacion"]), "coversub"), Spacer(1, 12 * mm)]
    story += table(["Elemento", "Valor"], [
        ["Proyecto", meta["proyecto"]], ["Escenario", meta["id"]], ["Fecha de generación", meta["generado"]],
        ["Método activo", meta["metodo_activo"]], ["Estado de los datos", meta["estado_datos"]],
        ["Versión del programa", f"{meta.get('version') or '—'} · commit {(meta.get('commit') or 'local')[:12]}"],
    ])
    story += [Spacer(1, 10 * mm), P("Documento generado automáticamente a partir de la instantánea única del escenario: "
                                    "todos los valores de este informe, del libro de Excel y del paquete ZIP con el mismo "
                                    "identificador provienen del mismo cálculo del servidor.", "small"), PageBreak()]

    # 2. Índice / información del proyecto -------------------------------------------------
    section("Información del proyecto y contenido")
    story += table(["Módulo", "Estado", "Observación"],
                   [[m["nombre"], m["estado"] if m["incluido"] else "no seleccionado", m["motivo"] or "—"]
                    for m in modules.values()])

    # 3. Resumen ejecutivo --------------------------------------------------------------------
    section("Resumen ejecutivo")
    peak = flood["flood"]["peak_m3_s"] if flood else None
    story.append(P(
        f"Para un evento de <b>P = {num(p, 1)} mm</b> con intensidad <b>i = {num(i, 1)} mm/h</b> sobre "
        f"<b>A = {num(area, 3)} km²</b>, el método racional estima una lámina de {num(rational['runoff_mm'], 2)} mm y un "
        f"caudal pico de {num(rational.get('peak_m3_s'), 3)} m³/s; el método SCS-CN estima {num(scs['runoff_mm'], 2)} mm "
        f"y {num(scs.get('peak_m3_s'), 3)} m³/s con el hidrograma triangular"
        + (f", y {num(peak, 3)} m³/s por convolución con el hidrograma unitario NRCS." if peak else ".")
        + f" Método activo: {escape(meta['metodo_activo'])}."))
    rows = [["Lámina escurrida", "mm", rational["runoff_mm"], scs["runoff_mm"]],
            ["Pérdidas", "mm", rational["losses_mm"], scs["losses_mm"]],
            ["Volumen escurrido", "m³", rational["volume_m3"], scs["volume_m3"]],
            ["Caudal pico", "m³/s", rational.get("peak_m3_s"), scs.get("peak_m3_s")],
            ["Coeficiente de evento Q/P", "—", rational["runoff_mm"] / p if p else None, scs["runoff_mm"] / p if p else None]]
    if simulation:
        rows.append(["Caudal pico en la salida (simulación 3D)", "m³/s", None, simulation["caudal_pico_salida_m3_s"]])
    story += table(["Indicador", "Unidad", "Racional", "SCS-CN"], rows)
    if snapshot.get("advertencias"):
        story.append(P("Advertencias del cálculo", "h2"))
        story += table(["N.º", "Advertencia"], [[k + 1, t] for k, t in enumerate(snapshot["advertencias"])])

    # 4. Objetivo y alcance -----------------------------------------------------------------
    section("Objetivo y alcance")
    story.append(P("Estimar la escorrentía superficial, el caudal pico y el volumen de un evento de lluvia en la cabecera de "
                   "Pamplona con métodos hidrológicos agregados (racional y SCS-CN), el hidrograma unitario NRCS y una "
                   "simulación distribuida conceptual sobre el modelo 3D. El alcance es hidrológico: no se calculan "
                   "profundidades, velocidades de inundación ni manchas de inundación, que requieren un modelo hidráulico "
                   "y un inventario completo del alcantarillado."))

    # 5. Localización ---------------------------------------------------------------------
    section("Localización y área de estudio")
    story.append(P(escape(meta["ubicacion"]) + ". Sistema de referencia de cálculo de la simulación 3D: "
                   + escape((simulation or {}).get("malla", {}).get("crs") or "MAGNA-SIRGAS / Origen-Nacional (EPSG:9377)") + "."))
    for key, caption in (("ciudad3d", "Vista del visor 3D al exportar"), ("mapa", "Mapa del área de estudio")):
        if key in images:
            story += [data_image(images[key]), P(f"Figura: {caption} (captura real de la aplicación).", "small")]

    # 6. Datos de entrada -----------------------------------------------------------------
    section("Datos de entrada")
    story += kv([
        ("Área de drenaje", "A", area, "km²", "area_km2"),
        ("Precipitación del evento", "P", p, "mm", "precipitation_mm"),
        ("Intensidad de diseño", "i", i, "mm/h", "intensity_mm_h"),
        ("Duración", "D", d_min, "min", "duration_minutes"),
        ("Tiempo de concentración", "Tc", tc, "min", "concentration_minutes"),
        ("C del resto de la cuenca", "C", entries["runoff_coefficient"], "—", "runoff_coefficient"),
        ("CN del resto de la cuenca", "CN", entries["curve_number"], "—", "curve_number"),
        ("Superficie impermeable", "fi", entries.get("impervious_pct"), "%", "impervious_pct"),
        ("Cobertura vegetal", "fv", entries.get("vegetation_pct"), "%", "vegetation_pct"),
        ("Humedad antecedente", "AMC", MOISTURE.get(entries.get("moisture"), entries.get("moisture")), "—", "moisture"),
        ("Relación de abstracción inicial", "λ", entries.get("initial_abstraction_ratio"), "—", "initial_abstraction_ratio"),
    ])

    # 7. Coberturas -----------------------------------------------------------------------
    section("Coberturas y parámetros equivalentes")
    fi, fv = (entries.get("impervious_pct") or 0) / 100, (entries.get("vegetation_pct") or 0) / 100
    fr = max(0.0, 1 - fi - fv)
    covers = [["Superficie impermeable", fi * 100, fi * area, entries.get("impervious_coefficient"), entries.get("impervious_curve_number")],
              ["Cobertura vegetal", fv * 100, fv * area, entries.get("vegetation_coefficient"), entries.get("vegetation_curve_number")],
              ["Resto de la cuenca", fr * 100, fr * area, entries["runoff_coefficient"], entries["curve_number"]]]
    story += table(["Cobertura", "Fracción (%)", "Área (km²)", "C", "CN"], covers)
    story.append(equation("C_eq = Σ fⱼ·Cⱼ",
                          " + ".join(f"{num(r[1] / 100, 3)}·{num(r[3], 2)}" for r in covers),
                          num(comp.get("effective_coefficient"), 4)))
    story.append(equation("CN_eq = Σ fⱼ·CNⱼ",
                          " + ".join(f"{num(r[1] / 100, 3)}·{num(r[4], 1)}" for r in covers),
                          num(comp.get("effective_curve_number"), 2)))

    # 8. Metodología ----------------------------------------------------------------------
    section("Metodología")
    story += table(["Componente", "Método", "Referencia"], [
        ["Lluvia media espacial", "Aritmética, polígonos de Thiessen e isoyetas por IDW", "Chow, Maidment y Mays (1988)"],
        ["Escorrentía de evento", "Método racional; número de curva SCS-CN con ajuste por humedad", "Kuichling (1889); NRCS NEH 630 caps. 9–10"],
        ["Hidrograma", "Hidrograma unitario adimensional NRCS y convolución discreta", "NRCS NEH 630 cap. 16"],
        ["Tormenta de diseño", "Bloque uniforme, hietograma triangular o bloques alternos a partir de la curva IDF", "Yen y Chow (1980); Chow et al. (1988)"],
        ["Cuenca y red de drenaje", "D8 sobre DEM acondicionado; órdenes de Strahler", "Jenson y Domingue (1988); Strahler (1957)"],
        ["Simulación 3D", "Exceso SCS-CN por celda y tránsito por depósitos lineales en la red D8 (zona 30 m o cabecera 8 m; velocidades TR-55)", "NRCS TR-55 (1986)"],
    ])

    # 9. Estaciones ------------------------------------------------------------------------
    section("Precipitación: estaciones y registros")
    records = stations.get("registros") or []
    if records:
        if stations.get("sinteticas"):
            story.append(P("<b>Atención:</b> valores sintéticos de demostración; no son observaciones de campo. "
                           + escape(stations.get("fuente") or ""), "status"))
        story += table(["Estación", "Longitud (°)", "Latitud (°)", "Lluvia (mm)", "Fecha"],
                       [[r.get("id"), r.get("longitude"), r.get("latitude"), r.get("precipitation_mm"), r.get("timestamp") or "—"]
                        for r in records], digits=5)
    else:
        story.append(not_executed(reason("estaciones")))

    # 10. Thiessen ---------------------------------------------------------------------------
    section("Polígonos de Thiessen")
    if rain:
        rows = [[r["station_id"], r["precipitation_mm"], r["area_km2"], r["weight"] * 100, r["contribution_mm"]]
                for r in rain["thiessen_areas"]]
        rows.append(["TOTAL", None, sum(r[2] for r in rows), sum(r[3] for r in rows), rain["thiessen_mm"]])
        story += table(["Estación", "Pᵢ (mm)", "Aᵢ (km²)", "Peso (%)", "Aporte Pᵢ·Aᵢ/A (mm)"], rows, digits=4, total_row=True)
        terms = " + ".join(f"{num(r['precipitation_mm'], 1)}·{num(r['area_km2'], 4)}" for r in rain["thiessen_areas"][:6])
        story.append(equation("P_T = Σ(Pᵢ·Aᵢ) / A", f"({terms}{' + …' if len(rain['thiessen_areas']) > 6 else ''}) / {num(rain['area_km2'], 4)}",
                              f"{num(rain['thiessen_mm'], 3)} mm"))
    else:
        story.append(not_executed(reason("thiessen")))

    # 11. Isoyetas -----------------------------------------------------------------------------
    section("Isoyetas")
    if rain:
        rows = [[f"F-{k + 1:02d}", r["lower_mm"], r["upper_mm"], r["representative_mm"], r["area_km2"], r["weight"] * 100,
                 r["contribution_mm"]] for k, r in enumerate(rain["isohyet_areas"])]
        rows.append(["TOTAL", None, None, None, sum(r[4] for r in rows), sum(r[5] for r in rows), rain["isohyet_mm"]])
        story += table(["Franja", "Isoyeta inferior (mm)", "Isoyeta superior (mm)", "P̄ⱼ (mm)", "Aⱼ (km²)", "Peso (%)",
                        "Aporte (mm)"], rows, digits=4, total_row=True)
        story.append(equation("P_I = Σ(P̄ⱼ·Aⱼ) / A", None, f"{num(rain['isohyet_mm'], 3)} mm (IDW, potencia {num(rain['idw_power'], 1)})"))
        story.append(bar_chart(["Aritmética", "Thiessen", "Isoyetas"],
                               [("Precipitación media", [rain["arithmetic_mm"], rain["thiessen_mm"], rain["isohyet_mm"]], TURQUOISE)],
                               "mm", height=50 * mm))
        story.append(P("Figura: comparación de los métodos de precipitación media.", "small"))
    else:
        story.append(not_executed(reason("isoyetas")))

    # 12. Tormenta e IDF ------------------------------------------------------------------
    section("Tormenta de diseño y curva IDF")
    if flood:
        storm = flood["storm"]
        idf = storm.get("idf")
        story.append(P(f"Distribución temporal: { {'bloques_alternos': 'bloques alternos desde la IDF', 'triangular': 'hietograma sintético triangular (Yen y Chow, 1980)'}.get(storm['mode'], 'bloque uniforme') }; "
                       f"Δt = {num(storm['dt_min'], 2)} min; lluvia total {num(storm['total_mm'], 2)} mm."))
        if storm.get("triangular"):
            tri = storm["triangular"]
            story.append(equation("h = 2·P / Td", f"2 · {num(storm['total_mm'], 2)} / {num(d_min / 60, 3)} h",
                                  f"{num(tri['peak_intensity_mm_h'], 2)} mm/h"))
            story.append(equation("ta = r · Td", f"{num(tri['advance_coefficient'], 2)} · {num(d_min, 1)} min",
                                  f"{num(tri['time_to_peak_min'], 1)} min"))
            story.append(P("Hietograma sintético triangular (Yen y Chow, 1980; Chow, Maidment y Mays, 1988, §14.4): la "
                           "intensidad crece linealmente hasta h en ta y decrece hasta cero en Td. Cada bloque es la integral "
                           "exacta del triángulo en su intervalo, de modo que la suma es P.", "small"))
        if idf:
            story.append(equation("i = K·T^m / (t + c)^n",
                                  f"{num(idf['k'], 1)}·{num(idf['return_period_years'], 0)}^{num(idf['m'], 3)} / "
                                  f"({num(d_min, 1)} + {num(idf['c'], 1)})^{num(idf['n'], 3)}",
                                  f"{num(idf.get('intensity_for_duration_mm_h'), 2)} mm/h"))
            story.append(P("Los coeficientes IDF son los ingresados en la aplicación; deben provenir de un estudio de la "
                           "estación de referencia.", "small"))
            durations = [5, 10, 15, 20, 30, 45, 60, 90, 120, 180]
            palette = [colors.HexColor(c) for c in RAMP[1:]] + [PETROL]
            story.append(line_chart([(f"T = {T} años", durations,
                                      [idf["k"] * T ** idf["m"] / (t + idf["c"]) ** idf["n"] for t in durations], palette[k])
                                     for k, T in enumerate([2, 5, 10, 25, 50, 100])], "duración (min)", "i (mm/h)"))
            story.append(P("Figura: curvas IDF para varios períodos de retorno.", "small"))
        dt = storm["dt_min"]
        story.append(bar_chart([num((k + 1) * dt, 0) for k in range(len(storm["rain_mm"]))],
                               [("Lluvia", storm["rain_mm"], colors.HexColor("#238CC7"))], "mm", height=48 * mm))
        story.append(P("Figura: hietograma de diseño (lluvia por intervalo; etiqueta = fin del intervalo en min).", "small"))
    else:
        story.append(not_executed(reason("crecida")))

    # 13. Racional -----------------------------------------------------------------------------
    section("Método racional")
    c = rational.get("coefficient")
    story.append(equation("Q = C·P", f"{num(c, 4)}·{num(p, 2)}", f"{num(rational['runoff_mm'], 3)} mm"))
    story.append(equation("Qp = C·i·A / 3,6", f"{num(c, 4)}·{num(i, 2)}·{num(area, 4)} / 3,6",
                          f"{num(rational.get('peak_m3_s'), 3)} m³/s"))
    story.append(equation("V = Q·A·1000", f"{num(rational['runoff_mm'], 3)}·{num(area, 4)}·1000",
                          f"{num(rational['volume_m3'], 1)} m³"))
    story += table(["Comprobación", "Resultado"], [
        ["D ≥ Tc", "Sí" if rational.get("duration_at_least_tc") else "No"],
        ["Área ≤ 0,8 km² (FHWA HEC-22)", "Sí" if rational.get("within_fhwa_recommended_area") else "No"],
    ] + [["Advertencia", w] for w in rational.get("warnings") or []])

    # 14. SCS-CN ---------------------------------------------------------------------------------
    section("Método del número de curva SCS-CN")
    cn = scs.get("adjusted_cn")
    story.append(equation("S = 25 400 / CN − 254", f"25 400 / {num(cn, 2)} − 254", f"{num(scs.get('retention_mm'), 3)} mm"))
    story.append(equation("Ia = λ·S", f"{num(scs.get('initial_abstraction_ratio'), 2)}·{num(scs.get('retention_mm'), 3)}",
                          f"{num(scs.get('initial_abstraction_mm'), 3)} mm"))
    ia = scs.get("initial_abstraction_used_mm") or 0
    if p > ia:
        story.append(equation("Q = (P − Ia)² / (P − Ia + S)",
                              f"({num(p, 2)} − {num(ia, 3)})² / ({num(p, 2)} − {num(ia, 3)} + {num(scs.get('retention_mm'), 3)})",
                              f"{num(scs['runoff_mm'], 3)} mm"))
    else:
        story.append(equation("Q = 0 porque P ≤ Ia", None, "0 mm"))
    if scs.get("unit_hydrograph_peak_time_h"):
        story.append(equation("qp = 0,208·A·Q / tp", f"0,208·{num(area, 4)}·{num(scs['runoff_mm'], 3)} / {num(scs['unit_hydrograph_peak_time_h'], 4)}",
                              f"{num(scs.get('peak_m3_s'), 3)} m³/s"))
    story += kv([
        ("CN de entrada", "CN", scs.get("input_cn"), "—", "Compuesto por coberturas"),
        ("CN ajustado por humedad", "CN′", cn, "—", MOISTURE.get(scs.get("moisture"), scs.get("moisture") or "")),
        ("Retención real", "F", scs.get("actual_retention_mm"), "mm", "P − Ia − Q"),
        ("Volumen escurrido", "V", scs["volume_m3"], "m³", "Q·A·1000"),
    ])

    # 15. Hidrograma -------------------------------------------------------------------------
    section("Hidrograma unitario NRCS y crecida")
    if flood:
        f, uh = flood["flood"], flood["flood"]["unit_hydrograph"]
        story.append(equation("tp = Δt/2 + tlag;  tlag = 0,6·Tc", f"{num(uh['dt_min'] / 60, 4)}/2 + {num(uh['lag_h'], 4)}",
                              f"{num(uh['tp_h'], 4)} h"))
        story.append(equation("qp = 0,208·A / tp (por mm)", f"0,208·{num(area, 4)} / {num(uh['tp_h'], 4)}",
                              f"{num(uh['qp_m3_s_mm'], 4)} m³/s/mm"))
        story.append(equation("Qₙ = Σ Pₘ·Uₙ₋ₘ₊₁ (convolución discreta)", None,
                              f"Qp = {num(f['peak_m3_s'], 3)} m³/s a {num(f['time_to_peak_min'], 1)} min"))
        story.append(hyetograph_hydrograph(f, flood["rational"]["peak_m3_s"], flood["dt_min"]))
        story.append(P("Figura: hietograma (lluvia en celeste, exceso en azul) e hidrograma de crecida por convolución.", "small"))
        story += kv([
            ("Volumen del hidrograma", "V", f["volume_m3"], "m³", "∫Q dt"),
            ("Volumen de exceso", "Ve", f["excess_volume_m3"], "m³", "Σ exceso·A"),
            ("Error de conservación", "—", f["volume_error_pct"], "%", "(V − Ve)/Ve"),
            ("Paso recomendado", "Δt_r", f["recommended_dt_min"], "min", "0,133·Tc"),
        ])
    else:
        story.append(not_executed(reason("hidrograma")))

    # 16. Comparación de métodos ----------------------------------------------------------
    section("Comparación de métodos")
    story.append(bar_chart(["Lámina (mm)", "Pérdidas (mm)", "Caudal pico (m³/s)"],
                           [("Racional", [rational["runoff_mm"], rational["losses_mm"], rational.get("peak_m3_s")], TURQUOISE),
                            ("SCS-CN", [scs["runoff_mm"], scs["losses_mm"], scs.get("peak_m3_s")], PETROL)], "valor"))
    story.append(P("Figura: racional frente a SCS-CN. Los métodos son independientes; las diferencias reflejan sus hipótesis "
                   "(C constante frente a pérdidas no lineales con abstracción inicial).", "small"))

    # 17. Escenarios ---------------------------------------------------------------------------
    section("Escenarios")
    scenarios = snapshot.get("escenarios") or []
    if scenarios:
        story += table(["Escenario", "Impermeable (%)", "Vegetación (%)", "P (mm)", "i (mm/h)", "Q racional (mm)",
                        "Q SCS-CN (mm)", "Qp racional (m³/s)", "Qp SCS-CN (m³/s)", "V SCS-CN (m³)"],
                       [[s["nombre"], s["entradas"]["impervious_pct"], s["entradas"]["vegetation_pct"],
                         s["entradas"]["precipitation_mm"], s["entradas"]["intensity_mm_h"], s["rational"]["runoff_mm"],
                         s["scs_cn"]["runoff_mm"], s["rational"].get("peak_m3_s"), s["scs_cn"].get("peak_m3_s"),
                         s["scs_cn"]["volume_m3"]] for s in scenarios], digits=2)
        story.append(bar_chart([s["nombre"] for s in scenarios],
                               [("Racional", [s["rational"]["runoff_mm"] for s in scenarios], TURQUOISE),
                                ("SCS-CN", [s["scs_cn"]["runoff_mm"] for s in scenarios], PETROL)], "lámina (mm)"))
        story.append(P("Figura: lámina escurrida por escenario.", "small"))
    else:
        story.append(not_executed(reason("escenarios")))

    # 18. Cuenca -------------------------------------------------------------------------------
    section("Cuenca, DEM y morfometría")
    if catchment and catchment.get("morfometria"):
        m = catchment["morfometria"]
        fo, re_, dr, cp = m["forma"], m["relieve"], m["drenaje"], m["cauce_principal"]
        story.append(P(escape(catchment.get("nombre") or "Cuenca delimitada") + ". DEM: "
                       + escape((catchment.get("dem") or {}).get("description") or "—") + "."))
        story += kv([
            ("Área", "A", fo["area_km2"], "km²", "D8"), ("Perímetro", "P", fo["perimetro_km"], "km", "Contorno suavizado"),
            ("Coeficiente de compacidad", "Kc", fo["coeficiente_compacidad"], "—", "0,282·P/√A"),
            ("Factor de forma", "Kf", fo["factor_forma"], "—", "A/Lb²"),
            ("Relieve", "H", re_["relieve_m"], "m", "Hmáx − Hmín"),
            ("Orden de Strahler", "u", dr["orden_maximo"], "—", "Red D8"),
            ("Densidad de drenaje", "Dd", dr["densidad_drenaje_km_km2"], "km/km²", "ΣL/A"),
            ("Longitud del cauce principal", "Lc", cp["longitud_km"], "km", "D8"),
            ("Pendiente 10-85", "S", cp["pendiente_10_85_pct"], "%", "Perfil del cauce"),
        ])
        tcs = (m.get("tiempo_concentracion") or {}).get("methods") or []
        if tcs:
            story.append(P("Tiempo de concentración por fórmulas empíricas", "h2"))
            story += table(["Método", "Tc (min)", "Fórmula"], [[t["name"], t["tc_min"], t["formula"]] for t in tcs], digits=1)
        prof = cp["perfil"]
        story.append(line_chart([("Perfil del cauce", prof["distancia_km"], prof["cota_m"], PETROL)], "distancia (km)", "cota (m)"))
        story.append(P("Figura: perfil longitudinal del cauce principal (cotas absolutas; eje vertical desde 0).", "small"))
    else:
        story.append(not_executed(reason("cuenca")))

    # 19. Simulación 3D ---------------------------------------------------------------------------
    section("Simulación 3D integrada de lluvia y escorrentía")
    if simulation:
        s = simulation
        story.append(P("La simulación del visor 3D usa el mismo evento (P, D y humedad) del escenario. El exceso de lluvia se "
                       "calcula con SCS-CN para el CN de la cobertura de cada celda y se transita celda a celda por la red D8 "
                       "con depósitos lineales. Es un modelo hidrológico conceptual: el color representa caudal de tránsito, "
                       "no profundidad ni extensión de inundación."))
        story += kv([
            ("Precipitación", "P", s["evento"]["precipitation_mm"], "mm", "Evento compartido"),
            ("Duración", "D", s["evento"]["duration_min"], "min", "Evento compartido"),
            ("Intensidad", "i", s["intensidad_mm_h"], "mm/h", "P/D"),
            ("Área simulada", "A", s["resumen_evento"]["area_km2"], "km²", f"Malla de {s.get('malla', {}).get('cell_m', 8):g} m"),
            ("CN medio", "CN", s["resumen_evento"]["mean_cn"], "—", "Coberturas por celda, suelo C"),
            ("Volumen generado", "Vg", s["volumen_generado_m3"], "m³", "Σ exceso·área"),
            ("Volumen salido", "Vs", s["volumen_salido_m3"], "m³", "Salidas y bordes"),
            ("Volumen en tránsito", "Vt", s["volumen_en_transito_m3"], "m³", "Al final"),
            ("Error de balance", "—", s["error_balance_pct"], "%", "(Vg − Vs − Vt)/Vg"),
            ("Caudal pico en la salida", "Qp", s["caudal_pico_salida_m3_s"], "m³/s", "Hidrograma de salida"),
            ("Tiempo al pico", "tp", s["tiempo_pico_salida_min"], "min", "Hidrograma de salida"),
            ("Paso de tiempo", "Δt", s["paso_s"], "s", "min(L/V)"),
        ])
        hyd = s["hidrograma"]
        story.append(line_chart([("Caudal en la salida (m³/s)", [h["t_min"] for h in hyd], [h["q_m3_s"] for h in hyd], PETROL)],
                                "tiempo (min)", "Q (m³/s)"))
        story.append(P("Figura: hidrograma en la salida de la malla de simulación.", "small"))
        if "ciudad3d_simulacion" in images:
            story += [data_image(images["ciudad3d_simulacion"]), P("Figura: captura del visor 3D durante la simulación.", "small")]
    else:
        story.append(not_executed(reason("simulacion")))

    # 20. Intensidad espacial ------------------------------------------------------------------
    section("Intensidad espacial de la escorrentía")
    if simulation:
        s = simulation
        story += [ramp_legend(s["escala"]), Spacer(1, 4)]
        story.append(P(f"Escala {escape(s['escala']['modo'])}: {escape(s['escala']['criterio_maximo'])}.", "small"))
        story += table(["Clase", "Desde (m³/s)", "Hasta (m³/s)", "Celdas", "Área (km²)", "Porcentaje (%)"],
                       [[d["clase"], d["desde"], d["hasta"], d["celdas"], d["area_km2"], d["porcentaje"]]
                        for d in s["distribucion"]], digits=4)
        story.append(bar_chart([d["clase"] for d in s["distribucion"]],
                               [("Área (km²)", [d["area_km2"] for d in s["distribucion"]], TURQUOISE)], "km²",
                               bar_colors=[d["color"] for d in s["distribucion"]], height=48 * mm))
        story.append(P("Celdas de mayor caudal pico (20 primeras; la lista completa está en el Excel y en el CSV del paquete)", "h2"))
        story += table(["Celda", "Fila", "Columna", "x local (m)", "y local (m)", "Caudal pico (m³/s)", "Tiempo al pico (min)",
                        "Área contribuyente (km²)", "Clase"],
                       [[c["celda"], c["fila"], c["columna"], c["x_local_m"], c["y_local_m"], c["caudal_pico_m3_s"],
                         c["tiempo_pico_min"], c["area_contribuyente_km2"], c["clase"]] for c in s["celdas_mayor_caudal"][:20]],
                       digits=3)
    else:
        story.append(not_executed(reason("intensidad")))

    # 21. Balance -----------------------------------------------------------------------------
    section("Balance hídrico")
    rb, sb = rational["water_balance"], scs["water_balance"]
    story += table(["Componente", "Racional (m³)", "SCS-CN (m³)"], [
        ["Precipitación", rb["precipitation_m3"], sb["precipitation_m3"]],
        ["Escorrentía", rb["outflow_m3"], sb["outflow_m3"]],
        ["Otras pérdidas", rb["other_losses_m3"], sb["other_losses_m3"]],
        ["Cambio de almacenamiento", rb["storage_change_m3"], sb["storage_change_m3"]],
        ["Residuo", rb["residual_m3"], sb["residual_m3"]],
    ], digits=2)
    story.append(equation("P·A = V + pérdidas + ΔS + R", None, f"R racional = {num(rb['residual_m3'], 6)} m³; R SCS-CN = {num(sb['residual_m3'], 6)} m³"))

    # 22. Validación ---------------------------------------------------------------------------
    section("Validación y control de calidad")
    story += table(["Control", "Resultado", "Observación"], [[v["control"], v["resultado"], v["observacion"]] for v in snapshot["validacion"]])

    # 23. Análisis ---------------------------------------------------------------------------
    section("Análisis de resultados")
    ratio = (rational.get("peak_m3_s") or 0) / scs["peak_m3_s"] if scs.get("peak_m3_s") else None
    text = (f"El coeficiente de evento es {num(rational['runoff_mm'] / p if p else None, 3)} con el método racional y "
            f"{num(scs['runoff_mm'] / p if p else None, 3)} con SCS-CN. ")
    if ratio:
        text += f"El pico racional es {num(ratio, 2)} veces el pico SCS-CN del hidrograma triangular. "
    if flood:
        text += (f"La convolución con el hidrograma unitario da {num(flood['flood']['peak_m3_s'], 3)} m³/s, con un error de "
                 f"conservación de volumen de {num(flood['flood']['volume_error_pct'], 4)} %. ")
    if simulation:
        top = simulation["distribucion"][-1]
        text += (f"En la simulación distribuida, {num(top['area_km2'], 4)} km² quedan en la clase «{escape(top['clase'])}» "
                 f"de caudal de tránsito; esas celdas corresponden a los ejes de concentración del flujo D8.")
    story.append(P(text))

    # 24. Limitaciones -----------------------------------------------------------------------
    section("Limitaciones y supuestos")
    limits = ["Los métodos racional y SCS-CN son agregados y suponen lluvia uniforme sobre la cuenca.",
              "La red de alcantarillado disponible no es un inventario completo; no se modela su capacidad.",
              "La simulación 3D es hidrológica conceptual (depósitos lineales sobre D8): no calcula profundidades, "
              "velocidades ni extensión de inundación.",
              "El grupo hidrológico de suelo C se asume en toda la malla de simulación por falta de un mapa de suelos detallado."]
    if stations.get("sinteticas"):
        limits.append("Las estaciones del ejemplo tienen lluvia sintética; no son registros medidos.")
    limits += (simulation or {}).get("supuestos", [])
    story += table(["N.º", "Limitación o supuesto"], [[k + 1, t] for k, t in enumerate(dict.fromkeys(limits))])

    # 25. Conclusiones -----------------------------------------------------------------------
    section("Conclusiones")
    story.append(P(f"Con el método activo ({escape(meta['metodo_activo'])}) el caudal pico estimado es "
                   f"{num((rational if meta['metodo_activo'] == 'Racional' else scs).get('peak_m3_s'), 3)} m³/s y el volumen "
                   f"escurrido {num((rational if meta['metodo_activo'] == 'Racional' else scs)['volume_m3'], 1)} m³. "
                   "Los resultados dependen de los parámetros ingresados y deben contrastarse con información local "
                   "(IDF de estación, aforos y catastro de redes) antes de usarse en diseño."))

    # 26. Referencias ------------------------------------------------------------------------
    section("Referencias y fuentes de datos")
    story += table(["Elemento", "Referencia"], [[s_["elemento"], s_["referencia"]] for s_ in snapshot["fuentes"]])

    # 27. Anexos -------------------------------------------------------------------------------
    section("Anexos")
    if flood:
        f = flood["flood"]
        story.append(P("Anexo A. Serie temporal del hidrograma de crecida", "h2"))
        story += table(["t (min)", "Lluvia (mm)", "Exceso (mm)", "Pérdidas (mm)", "Q (m³/s)"],
                       [[f["times_min"][j], f["rain_mm"][j - 1] if 0 < j <= len(f["rain_mm"]) else 0.0,
                         f["excess_mm"][j - 1] if 0 < j <= len(f["excess_mm"]) else 0.0,
                         f["losses_mm"][j - 1] if 0 < j <= len(f["losses_mm"]) else 0.0, f["flow_m3_s"][j]]
                        for j in range(len(f["times_min"]))], digits=4)
    story.append(P("Anexo B. Archivos complementarios", "h2"))
    story.append(P("El paquete ZIP de la exportación incluye el libro de Excel, este informe, la instantánea JSON, el CSV de "
                   "intensidad espacial, el GeoTIFF de caudal pico y las capas GeoJSON/GPKG, todos con el identificador "
                   f"{escape(meta['id'])}."))

    buffer = io.BytesIO()
    doc = _document(buffer, meta)
    doc.build(_flatten(story), canvasmaker=lambda *a, **k: _NumberedCanvas(*a, meta=meta, **k))
    return buffer.getvalue()
