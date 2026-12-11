"""Informe técnico en PDF: memoria de cálculo hidrológico estructurada.

El informe no calcula nada propio: recibe el resultado de ``/api/runoff`` (recalculado en el
servidor a partir de los datos de entrada) y lo presenta con las ecuaciones de science.py y
scs_cn.py, sin modificarlas. La tipografía es Helvetica (WinAnsi), así que se evitan símbolos
fuera de ese juego de caracteres (λ, ≈, ≥): se escriben con letras.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from html import escape

from reportlab.graphics.shapes import Drawing, Line, Polygon, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

GREEN = colors.HexColor("#2f6b4a")
GREEN_SOFT = colors.HexColor("#e6f4ea")
WATER = colors.HexColor("#1f86a6")
WATER_SOFT = colors.HexColor("#e3f4f9")
GRAY = colors.HexColor("#5f6f6b")
GRAY_LINE = colors.HexColor("#c3ccc9")
GRAY_SOFT = colors.HexColor("#f2f6f4")
TEXT = colors.HexColor("#1d2b2a")

MOISTURE = {"dry": "seca (AMC I)", "normal": "normal (AMC II)", "wet": "húmeda (AMC III)"}
METHOD = {"rational": "Método racional", "scs_cn": "Método SCS-CN (NRCS)"}


def _number(value, digits=2):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, (int, float)):
        text = f"{value:,.{digits}f}"
        return text.replace(",", " ").replace(".", ",")
    return escape(str(value))


def _styles():
    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.2, leading=13,
                          textColor=TEXT, alignment=TA_LEFT, spaceAfter=4)
    return {
        "title": ParagraphStyle("title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22,
                                textColor=GREEN, alignment=TA_LEFT, spaceAfter=2),
        "subtitle": ParagraphStyle("subtitle", parent=body, fontSize=10.5, textColor=GRAY, spaceAfter=10),
        "h1": ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=12.5, leading=16,
                             textColor=GREEN, spaceBefore=12, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=10.2, leading=14,
                             textColor=WATER, spaceBefore=6, spaceAfter=3),
        "body": body,
        "small": ParagraphStyle("small", parent=body, fontSize=7.8, leading=10.5, textColor=GRAY),
        "cell": ParagraphStyle("cell", parent=body, fontSize=8.4, leading=11, spaceAfter=0),
        "cellb": ParagraphStyle("cellb", parent=body, fontName="Helvetica-Bold", fontSize=8.4, leading=11, spaceAfter=0),
        "eq": ParagraphStyle("eq", parent=body, fontName="Courier", fontSize=8.8, leading=12.5, leftIndent=10,
                             textColor=TEXT, backColor=GRAY_SOFT, borderPadding=(4, 6, 4, 6), spaceBefore=3, spaceAfter=7),
    }


def _table(rows, widths, styles, header=True, zebra=True, align_right_from=None):
    data = [[Paragraph(cell if isinstance(cell, str) else _number(cell), styles["cellb" if header and r == 0 else "cell"])
             for cell in row] for r, row in enumerate(rows)]
    table = Table(data, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, GRAY_LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), GREEN_SOFT), ("LINEBELOW", (0, 0), (-1, 0), 0.9, GREEN)]
    if zebra:
        commands.append(("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, GRAY_SOFT]))
    if align_right_from is not None:
        commands.append(("ALIGN", (align_right_from, 0), (-1, -1), "RIGHT"))
    table.setStyle(TableStyle(commands))
    return table


def _hydrograph(result, inputs, method):
    """Hidrograma triangular NRCS (tb = 2,67 tp) y pico racional, igual que en la interfaz."""
    scs, rational = result["scs_cn"], result["rational"]
    tp_h = scs.get("unit_hydrograph_peak_time_h")
    if not tp_h or scs.get("peak_m3_s") is None:
        return None
    width, height = 170 * mm, 62 * mm
    left, bottom, right, top = 16 * mm, 10 * mm, 4 * mm, 8 * mm
    tp = tp_h * 60
    tb = 2.67 * tp
    tc = inputs["concentration_minutes"]
    duration = inputs["duration_minutes"]
    t_max = max(tb, tc, duration) * 1.1
    q_scs, q_rat = scs["peak_m3_s"], rational["peak_m3_s"]
    q_max = max(q_scs, q_rat, 1e-6) * 1.2

    def x(t):
        return left + t / t_max * (width - left - right)

    def y(q):
        return bottom + q / q_max * (height - bottom - top)

    drawing = Drawing(width, height)
    for k in range(5):
        q = q_max * k / 4
        drawing.add(Line(left, y(q), width - right, y(q), strokeColor=GRAY_LINE, strokeWidth=0.3))
        drawing.add(String(left - 2, y(q) - 2.5, _number(q, 2), fontName="Helvetica", fontSize=6.5,
                           fillColor=GRAY, textAnchor="end"))
    for k in range(6):
        t = t_max * k / 5
        drawing.add(String(x(t), bottom - 8, _number(t, 0), fontName="Helvetica", fontSize=6.5,
                           fillColor=GRAY, textAnchor="middle"))
    drawing.add(Polygon([x(0), y(0), x(duration), y(0), x(duration), y(q_max * 0.04), x(0), y(q_max * 0.04)],
                        fillColor=WATER_SOFT, strokeColor=None))
    drawing.add(Polygon([x(0), y(0), x(tp), y(q_scs), x(tb), y(0)], fillColor=colors.HexColor("#94d5e8"),
                        strokeColor=WATER, strokeWidth=1.4 if method == "scs_cn" else 0.8))
    drawing.add(Line(x(0), y(q_rat), x(t_max), y(q_rat), strokeColor=GREEN,
                     strokeWidth=1.4 if method == "rational" else 0.8, strokeDashArray=[4, 3]))
    drawing.add(Line(left, bottom, width - right, bottom, strokeColor=TEXT, strokeWidth=0.6))
    drawing.add(Line(left, bottom, left, height - top + 4, strokeColor=TEXT, strokeWidth=0.6))
    drawing.add(String(x(tp) + 3, y(q_scs) + 3, f"SCS-CN: Qp = {_number(q_scs, 3)} m³/s; tp = {_number(tp, 1)} min",
                       fontName="Helvetica-Bold", fontSize=7, fillColor=WATER))
    drawing.add(String(width - right, y(q_rat) + 3, f"Racional: Qp = {_number(q_rat, 3)} m³/s (t = Tc)",
                       fontName="Helvetica-Bold", fontSize=7, fillColor=GREEN, textAnchor="end"))
    drawing.add(String(width - right, 1, "tiempo (min)", fontName="Helvetica", fontSize=7, fillColor=GRAY,
                       textAnchor="end"))
    drawing.add(String(2, height - 6, "Q (m³/s)", fontName="Helvetica", fontSize=7, fillColor=GRAY))
    return drawing


def _page_decor(build):
    commit = (build or {}).get("commit") or "local"
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def draw(canvas, doc):
        canvas.saveState()
        page_width, page_height = A4
        canvas.setFillColor(GREEN)
        canvas.rect(0, page_height - 6 * mm, page_width, 6 * mm, stroke=0, fill=1)
        canvas.setFillColor(WATER)
        canvas.rect(0, page_height - 7.2 * mm, page_width, 1.2 * mm, stroke=0, fill=1)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRAY)
        canvas.drawString(18 * mm, 10 * mm, f"HydroPamplona AI · Memoria de cálculo hidrológico · versión {commit[:7]} · {stamp}")
        canvas.drawRightString(page_width - 18 * mm, 10 * mm, f"Página {doc.page}")
        canvas.setStrokeColor(GRAY_LINE)
        canvas.line(18 * mm, 13 * mm, page_width - 18 * mm, 13 * mm)
        canvas.restoreState()

    return draw


def _flood_drawing(flood: dict, rational_peak: float, dt: float):
    """Hietograma invertido (lluvia y exceso) sobre el hidrograma por convolución."""
    width, height = 170 * mm, 80 * mm
    left, right, top, bottom = 16 * mm, 12 * mm, 4 * mm, 10 * mm
    band = 22 * mm
    times, flow = flood["times_min"], flood["flow_m3_s"]
    rain, excess = flood["rain_mm"], flood["excess_mm"]
    t_end = max(times[-1], 1)
    q_max = max(max(flow), rational_peak, 1e-6) * 1.15
    r_max = max(max(rain), 1e-6)
    q_top = height - top - band - 6 * mm

    def x(t):
        return left + t / t_end * (width - left - right)

    def y(q):
        return bottom + q / q_max * (q_top - bottom)

    def yr(r):
        return height - top - r / r_max * band

    d = Drawing(width, height)
    d.add(Line(left, height - top, width - right, height - top, strokeColor=TEXT, strokeWidth=0.5))
    for i, r in enumerate(rain):
        x0, x1 = x(i * dt), x((i + 1) * dt)
        d.add(Polygon([x0, height - top, x1, height - top, x1, yr(r), x0, yr(r)], fillColor=colors.HexColor("#a9dcec"), strokeColor=None))
        d.add(Polygon([x0, height - top, x1, height - top, x1, yr(excess[i]), x0, yr(excess[i])], fillColor=WATER, strokeColor=None))
    d.add(String(width - right + 2, yr(r_max) - 2, f"{_number(r_max, 1)} mm", fontName="Helvetica", fontSize=6.5, fillColor=GRAY))
    for k in range(5):
        q = q_max * k / 4
        d.add(Line(left, y(q), width - right, y(q), strokeColor=GRAY_LINE, strokeWidth=0.3))
        d.add(String(left - 2, y(q) - 2.5, _number(q, 2), fontName="Helvetica", fontSize=6.5, fillColor=GRAY, textAnchor="end"))
    for k in range(7):
        t = t_end * k / 6
        d.add(String(x(t), bottom - 8, _number(t, 0), fontName="Helvetica", fontSize=6.5, fillColor=GRAY, textAnchor="middle"))
    points = [coordinate for t, q in zip(times, flow) for coordinate in (x(t), y(q))]
    d.add(Polygon(points + [x(times[-1]), y(0), x(times[0]), y(0)], fillColor=colors.HexColor("#d7eef6"), strokeColor=None))
    from reportlab.graphics.shapes import PolyLine
    d.add(PolyLine(points, strokeColor=WATER, strokeWidth=1.4))
    d.add(Line(left, y(rational_peak), width - right, y(rational_peak), strokeColor=GREEN, strokeWidth=0.9, strokeDashArray=[4, 3]))
    d.add(String(width - right, y(rational_peak) + 3, f"Racional {_number(rational_peak, 3)} m³/s", fontName="Helvetica-Bold",
                 fontSize=7, fillColor=GREEN, textAnchor="end"))
    peak_t, peak_q = flood["time_to_peak_min"], flood["peak_m3_s"]
    d.add(String(x(peak_t) + 4, y(peak_q) + 3, f"Qp = {_number(peak_q, 3)} m³/s a {_number(peak_t, 0)} min",
                 fontName="Helvetica-Bold", fontSize=7, fillColor=WATER))
    d.add(Line(left, bottom, width - right, bottom, strokeColor=TEXT, strokeWidth=0.6))
    d.add(Line(left, bottom, left, q_top, strokeColor=TEXT, strokeWidth=0.6))
    d.add(String(width - right, 1, "tiempo (min)", fontName="Helvetica", fontSize=7, fillColor=GRAY, textAnchor="end"))
    d.add(String(2, q_top + 2, "Q (m³/s)", fontName="Helvetica", fontSize=7, fillColor=GRAY))
    return d


def technical_report(*, title: str, inputs: dict, result: dict, method: str, rows: list[dict] | None = None,
                     dataset: str | None = None, build: dict | None = None, flood: dict | None = None) -> bytes:
    """Return a structured PDF: entradas, métodos, resultados, balance, avisos, anexos."""
    s = _styles()
    rational, scs = result["rational"], result["scs_cn"]
    composition = result.get("composition") or {}
    area = inputs["area_km2"]
    rain = inputs["precipitation_mm"]
    active = result[method]
    content_width = A4[0] - 36 * mm
    elements = []

    # Encabezado
    elements += [
        Paragraph(escape(title[:200]), s["title"]),
        Paragraph(f"Memoria de cálculo hidrológico de evento · Pamplona, Norte de Santander · {METHOD[method]} como método activo",
                  s["subtitle"]),
    ]

    # Resumen ejecutivo
    ratio = active["runoff_mm"] / rain if rain > 0 else 0
    summary = [
        ["Indicador", "Valor", "Unidad"],
        ["Precipitación del evento (P)", _number(rain, 1), "mm"],
        ["Lámina de escorrentía directa (Q)", _number(active["runoff_mm"], 2), "mm"],
        ["Fracción que escurre (Q/P)", _number(ratio * 100, 1), "%"],
        ["Caudal pico (Qp)", _number(active["peak_m3_s"], 3), "m³/s"],
        ["Caudal específico", _number(None if active["peak_m3_s"] is None else active["peak_m3_s"] * 1000 / (area * 100), 1), "L/s·ha"],
        ["Volumen de escorrentía", _number(active["volume_m3"], 0), "m³"],
    ]
    elements += [Paragraph("1. Resumen de resultados", s["h1"]),
                 _table(summary, [95 * mm, 45 * mm, 30 * mm], s, align_right_from=1)]

    # Objeto y alcance
    elements += [
        Paragraph("2. Objeto y alcance", s["h1"]),
        Paragraph("Estimar la respuesta hidrológica de una cuenca urbana o periurbana ante una tormenta de diseño: "
                  "lámina escurrida, volumen y caudal pico a la salida. Se aplican dos métodos de hidrología de evento "
                  "(racional y SCS-CN) con los mismos datos de entrada para contrastarlos.", s["body"]),
        Paragraph("No es un modelo hidráulico: no calcula profundidades, velocidades en la red de drenaje, remanso ni "
                  "manchas de inundación. Los resultados son estimaciones de planificación y requieren verificación "
                  "local (curvas IDF de estaciones IDEAM, período de retorno de la Resolución 0330 de 2017, "
                  "levantamiento de la red) antes de usarse en diseño.", s["body"]),
    ]

    # Datos de entrada
    impervious = inputs.get("impervious_pct", 0)
    vegetation = inputs.get("vegetation_pct", 0)
    data = [
        ["Parámetro", "Símbolo", "Valor", "Unidad"],
        ["Área de drenaje", "A", _number(area, 4), "km²"],
        ["Precipitación acumulada del evento", "P", _number(rain, 2), "mm"],
        ["Intensidad de diseño", "i", _number(inputs["intensity_mm_h"], 2), "mm/h"],
        ["Duración de la lluvia", "D", _number(inputs.get("duration_minutes"), 1), "min"],
        ["Tiempo de concentración", "Tc", _number(inputs.get("concentration_minutes"), 1), "min"],
        ["Coeficiente de escorrentía del área restante", "C", _number(inputs["runoff_coefficient"], 3), "—"],
        ["Número de curva del área restante", "CN", _number(inputs["curve_number"], 1), "—"],
        ["Superficie impermeable (C 0,90; CN 98)", "—", _number(impervious, 1), "%"],
        ["Cobertura vegetal (C 0,20; CN 61)", "—", _number(vegetation, 1), "%"],
        ["Humedad antecedente", "AMC", MOISTURE.get(inputs.get("moisture", "normal"), "—"), "—"],
        ["Relación de abstracción inicial", "Ia/S", _number(inputs.get("initial_abstraction_ratio", 0.2), 2), "—"],
    ]
    elements += [Paragraph("3. Datos de entrada", s["h1"]),
                 _table(data, [88 * mm, 22 * mm, 38 * mm, 22 * mm], s, align_right_from=2),
                 Paragraph("Los coeficientes de las superficies impermeable y vegetal son fijos en la plataforma; el resto "
                           "del área usa C y CN ingresados. El usuario es responsable de la representatividad de la "
                           "lluvia de diseño.", s["small"])]

    # Metodología
    elements += [
        Paragraph("4. Metodología y ecuaciones", s["h1"]),
        Paragraph("4.1 Parámetros compuestos por área", s["h2"]),
        Paragraph("C y CN equivalentes como media ponderada por la fracción de área f de cada cobertura:", s["body"]),
        Paragraph("C_eq = sum(f_k · C_k)<br/>CN_eq = sum(f_k · CN_k)", s["eq"]),
        _table([
            ["Cobertura", "Fracción de área", "C", "CN"],
            ["Impermeable", f"{_number(impervious, 1)} %", "0,90", "98"],
            ["Vegetal", f"{_number(vegetation, 1)} %", "0,20", "61"],
            ["Resto", f"{_number(composition.get('remainder_pct'), 1)} %", _number(inputs["runoff_coefficient"], 3), _number(inputs["curve_number"], 1)],
            ["<b>Equivalente</b>", "100 %", f"<b>{_number(composition.get('effective_coefficient'), 3)}</b>",
             f"<b>{_number(composition.get('effective_curve_number'), 1)}</b>"],
        ], [60 * mm, 40 * mm, 35 * mm, 35 * mm], s, align_right_from=1),
        Paragraph("4.2 Método racional (FHWA HEC-22, §4.2.2)", s["h2"]),
        Paragraph("Qp = C · i · A / 3,6<br/>[Qp en m³/s; i en mm/h; A en km²]", s["eq"]),
        Paragraph(f"Qp = {_number(rational['coefficient'], 3)} · {_number(inputs['intensity_mm_h'], 2)} · {_number(area, 4)} / 3,6 "
                  f"= <b>{_number(rational['peak_m3_s'], 3)} m³/s</b>. La lámina se aproxima como Q = C · P = "
                  f"{_number(rational['runoff_mm'], 2)} mm. Rango de referencia: A menor que 0,8 km² y D mayor o igual que Tc.", s["body"]),
        Paragraph("4.3 Método del número de curva SCS-CN (USDA TR-55, cap. 2)", s["h2"]),
        Paragraph("S = 25 400 / CN - 254<br/>Ia = (Ia/S) · S<br/>Q = (P - Ia)² / (P - Ia + S)  si P &gt; Ia;  Q = 0 en otro caso", s["eq"]),
        Paragraph(f"CN ajustado por humedad antecedente = {_number(scs.get('adjusted_cn'), 2)}; "
                  f"S = {_number(scs.get('retention_mm'), 2)} mm; Ia = {_number(scs.get('initial_abstraction_mm'), 2)} mm; "
                  f"Q = <b>{_number(scs['runoff_mm'], 3)} mm</b>. El ajuste por humedad usa las funciones de SWAT (2009).", s["body"]),
        Paragraph("4.4 Caudal pico SCS: hidrograma unitario triangular NRCS", s["h2"]),
        Paragraph("tp = D/2 + 0,6 · Tc<br/>Qp = 0,208 · A · Q / tp<br/>tb = 2,67 · tp<br/>"
                  "[tp en h; A en km²; Q en mm; 0,208 equivale al factor 484 en unidades inglesas]", s["eq"]),
        Paragraph(f"tp = {_number(scs.get('unit_hydrograph_peak_time_h'), 3)} h; Qp = <b>{_number(scs.get('peak_m3_s'), 3)} m³/s</b>. "
                  "Supone un único bloque de exceso de lluvia uniforme de duración D.", s["body"]),
    ]

    # Resultados
    def balance(value):
        wb = value.get("water_balance") or {}
        return wb.get("residual_m3"), wb.get("within_tolerance")

    rational_res, rational_ok = balance(rational)
    scs_res, scs_ok = balance(scs)
    comparison = [
        ["Magnitud", "Unidad", "Racional", "SCS-CN"],
        ["Lámina escurrida (Q)", "mm", _number(rational["runoff_mm"], 3), _number(scs["runoff_mm"], 3)],
        ["Pérdidas (infiltración y retención)", "mm", _number(rational["losses_mm"], 3), _number(scs["losses_mm"], 3)],
        ["Coeficiente equivalente Q/P", "—", _number(rational["runoff_mm"] / rain if rain else 0, 3),
         _number(scs["runoff_mm"] / rain if rain else 0, 3)],
        ["Caudal pico (Qp)", "m³/s", _number(rational["peak_m3_s"], 3), _number(scs.get("peak_m3_s"), 3)],
        ["Volumen de escorrentía", "m³", _number(rational["volume_m3"], 1), _number(scs["volume_m3"], 1)],
        ["Volumen de lluvia (P · A)", "m³", _number(rain * area * 1000, 1), _number(rain * area * 1000, 1)],
        ["Residuo del balance de volumen", "m³", _number(rational_res, 6), _number(scs_res, 6)],
        ["Balance dentro de la tolerancia", "—", _number(rational_ok), _number(scs_ok)],
    ]
    elements += [Paragraph("5. Resultados", s["h1"]),
                 Paragraph("5.1 Comparación de métodos", s["h2"]),
                 _table(comparison, [70 * mm, 20 * mm, 40 * mm, 40 * mm], s, align_right_from=1)]
    drawing = _hydrograph(result, inputs, method)
    if drawing is not None:
        elements += [KeepTogether([
            Paragraph("5.2 Hidrograma de respuesta", s["h2"]),
            drawing,
            Paragraph("Triángulo azul: hidrograma unitario NRCS escalado a la lámina SCS-CN (su área es igual al volumen "
                      "escurrido). Línea verde: caudal pico racional, un valor único alcanzado en t = Tc, no un hidrograma. "
                      "Banda celeste: duración de la lluvia.", s["small"]),
        ])]

    if flood:
        f, storm, rat = flood["flood"], flood["storm"], flood["rational"]
        uh = f["unit_hydrograph"]
        idf = storm.get("idf")
        storm_text = (f"Bloques alternos desde la curva IDF i = {_number(idf['k'], 1)} · T^{_number(idf['m'], 3)} / (t + {_number(idf['c'], 1)})^{_number(idf['n'], 3)} "
                      f"con T = {_number(idf['return_period_years'], 0)} años." if idf else
                      (f"Hietograma sintético triangular (Yen y Chow, 1980): pico h = 2P/Td = "
                       f"{_number(storm['triangular']['peak_intensity_mm_h'], 1)} mm/h en ta = r·Td = "
                       f"{_number(storm['triangular']['time_to_peak_min'], 1)} min." if storm.get("triangular") else
                       "Bloque uniforme: la lámina P se reparte por igual en los intervalos de la duración D."))
        elements += [
            Paragraph("5.3 Hidrograma de crecida por convolución", s["h2"]),
            Paragraph(f"Hietograma de diseño: {storm_text} Intervalo de cálculo Δt = {_number(flood['dt_min'], 2)} min "
                      f"(NEH 630 recomienda cerca de 0,133·Tc = {_number(f['recommended_dt_min'], 2)} min). El exceso de cada intervalo "
                      "se obtiene con SCS-CN sobre la lluvia acumulada y se convoluciona con el hidrograma unitario adimensional "
                      "curvilíneo del NRCS (NEH 630, cap. 16, tabla 16-1).", s["body"]),
            Paragraph("tlag = 0,6 · Tc      tp = Δt/2 + tlag      qp = 0,208 · A / tp  [m³/s por mm]<br/>"
                      "Q(n) = sum( Pe(k) · U(n - k + 1) )", s["eq"]),
            _table([
                ["Magnitud", "Valor", "Unidad"],
                ["Tiempo de retardo tlag", _number(uh["lag_h"] * 60, 2), "min"],
                ["Tiempo al pico del HU tp", _number(uh["tp_h"] * 60, 2), "min"],
                ["Pico del HU qp", _number(uh["qp_m3_s_mm"], 4), "m³/s por mm"],
                ["Factor de escala del HU (conservación de 1 mm)", _number(uh["volume_scale"], 4), "—"],
                ["Caudal pico del hidrograma", f"<b>{_number(f['peak_m3_s'], 3)}</b>", "m³/s"],
                ["Tiempo al pico desde el inicio de la lluvia", _number(f["time_to_peak_min"], 1), "min"],
                ["Volumen del hidrograma", _number(f["volume_m3"], 1), "m³"],
                ["Error de volumen frente a Pe · A", _number(f["volume_error_pct"], 6), "%"],
                ["Pico racional (C · Cf · i · A / 3,6)", _number(rat["peak_m3_s"], 3), "m³/s"],
                ["Factor de frecuencia Cf (HEC-22)", _number(rat["frequency_factor"], 2), "—"],
                ["Intensidad del racional", f"{_number(rat['intensity_mm_h'], 2)} ({escape(rat['intensity_source'])})", "mm/h"],
            ], [95 * mm, 45 * mm, 30 * mm], s, align_right_from=1),
            KeepTogether([_flood_drawing(f, rat["peak_m3_s"], flood["dt_min"]),
                          Paragraph("Barras celestes: lluvia por intervalo; azul oscuro: exceso que escurre. Curva: hidrograma por "
                                    "convolución. Línea verde: pico racional.", s["small"])]),
        ]
        for warning in f.get("warnings") or []:
            elements.append(Paragraph(f"• {escape(warning)}", s["body"]))

    # Avisos
    warnings = [f"Racional: {w}" for w in rational.get("warnings") or []] + [f"SCS-CN: {w}" for w in scs.get("warnings") or []]
    elements.append(Paragraph("6. Verificación de validez", s["h1"]))
    checks = [
        ["Comprobación", "Resultado"],
        ["Área menor que 0,8 km² (rango del método racional)", "Cumple" if rational.get("within_fhwa_recommended_area") else "No cumple"],
        ["Duración de la lluvia mayor o igual que Tc", {True: "Cumple", False: "No cumple", None: "Sin datos"}[rational.get("duration_at_least_tc")]],
        ["Coherencia P = i · D", "Cumple" if inputs.get("duration_minutes") and abs(inputs["intensity_mm_h"] * inputs["duration_minutes"] / 60 - rain) <= max(0.02, rain * 0.005) else "No cumple: P e i·D difieren"],
        ["Balance de volumen cerrado (ambos métodos)", "Cumple" if rational_ok and scs_ok else "Revisar"],
    ]
    elements.append(_table(checks, [120 * mm, 50 * mm], s))
    for warning in warnings:
        elements.append(Paragraph(f"• {escape(warning)}", s["body"]))

    # Supuestos y limitaciones
    elements += [
        Paragraph("7. Supuestos y limitaciones", s["h1"]),
        *[Paragraph(f"• {text}", s["body"]) for text in (
            "Lluvia uniforme en el espacio y en el tiempo durante la duración D (un solo bloque).",
            "Parámetros de cuenca concentrados: no se representa la red de drenaje ni su capacidad.",
            "El método racional da solo el caudal pico; su volumen C · P es una aproximación de evento.",
            "El CN compuesto por media ponderada puede subestimar la escorrentía de subáreas muy impermeables.",
            "Grupo hidrológico de suelo y coeficientes por cobertura sin calibración con aforos locales.",
            "Ningún valor supuesto se presenta como medición: las entradas son las del usuario.",
        )],
    ]

    # Referencias
    elements += [
        Paragraph("8. Referencias", s["h1"]),
        *[Paragraph(text, s["small"]) for text in (
            "FHWA (2024). Urban Drainage Design Manual, HEC-22, 4.ª ed., FHWA-HIF-24-006, §4.2.2 Método racional.",
            "USDA-SCS (1986). Urban Hydrology for Small Watersheds, TR-55, cap. 2.",
            "USDA-NRCS. National Engineering Handbook, parte 630, caps. 10 y 16 (hidrograma unitario).",
            "Neitsch et al. (2011). SWAT Theoretical Documentation 2009, §2:1.1.1 (ajuste por humedad antecedente).",
            "Ministerio de Vivienda (2017). Resolución 0330, Reglamento técnico del sector de agua potable y saneamiento básico (RAS), artículo 135.",
        )],
    ]

    # Anexo: tabla seleccionada
    if rows:
        columns = list(dict.fromkeys(field for row in rows for field in row))[:8]
        width = content_width / max(len(columns), 1)
        annex = [[escape(str(c).replace("_", " ")) for c in columns]]
        annex += [[r.get(c, "") if isinstance(r.get(c, ""), (int, float)) else escape(str(r.get(c, ""))[:120])
                   for c in columns] for r in rows]
        elements += [PageBreak(), Paragraph(f"Anexo A. {escape(dataset or 'Tabla de resultados')}", s["h1"]),
                     _table(annex, [width] * len(columns), s)]

    output = io.BytesIO()
    decor = _page_decor(build)
    SimpleDocTemplate(output, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=18 * mm, title=title[:200], author="HydroPamplona AI").build(
        elements, onFirstPage=decor, onLaterPages=decor)
    return output.getvalue()
