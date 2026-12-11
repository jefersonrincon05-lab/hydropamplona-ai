"""Libro de Excel completo de HydroLab a partir de la instantánea del escenario (snapshot.py).

Identidad visual del modelo «HydroLab_modelo_exportacion.xlsx»: banda azul petróleo, subtítulo en
azul claro, encabezados turquesa y filas alternadas. Los valores se escriben como números (el
redondeo es solo de formato), los textos nunca se recortan y cada hoja ajusta anchos, alturas,
filtros, paneles congelados y configuración de impresión. Un módulo no ejecutado se declara
expresamente en su hoja.
"""
from __future__ import annotations

import io
import math

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference, ScatterChart, Series
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

PETROL = "173B4D"
TURQUOISE = "137E92"
LIGHT = "EAF4F7"
WHITE = "FFFFFF"
GREY = "F2F5F7"
MUTED = "455D66"
RULE = "C9D6DC"

TITLE_FONT = Font(name="Calibri", size=14, bold=True, color=WHITE)
SUB_FONT = Font(name="Calibri", size=10, italic=True, color=MUTED)
META_FONT = Font(name="Calibri", size=9, color=MUTED)
HEAD_FONT = Font(name="Calibri", size=10, bold=True, color=WHITE)
BODY_FONT = Font(name="Calibri", size=10, color="1E2B30")
TOTAL_FONT = Font(name="Calibri", size=10, bold=True, color=PETROL)
SECTION_FONT = Font(name="Calibri", size=11, bold=True, color=TURQUOISE)
FILL_TITLE = PatternFill("solid", fgColor=PETROL)
FILL_SUB = PatternFill("solid", fgColor=LIGHT)
FILL_HEAD = PatternFill("solid", fgColor=TURQUOISE)
FILL_ALT = PatternFill("solid", fgColor=LIGHT)
FILL_TOTAL = PatternFill("solid", fgColor=GREY)
THIN = Side(style="thin", color=RULE)
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP_LIMIT = 60  # caracteres: a partir de aquí la columna se ajusta con texto en varias líneas

NUM = "#,##0.000"
NUM2 = "#,##0.00"
NUM4 = "0.0000"
INT = "#,##0"
PCT = "0.00%"
SCI = "0.000E+00"


def safe(value):
    """Protección contra inyección de fórmulas en celdas de texto."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) and not _is_number_text(value):
        return "'" + value
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _is_number_text(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


class SheetWriter:
    """Escribe bloques con estilo y lleva el registro de anchos y del primer encabezado de tabla."""

    def __init__(self, book: Workbook, name: str, title: str, subtitle: str, meta: dict):
        self.ws: Worksheet = book.create_sheet(name)
        self.row = 1
        self.widths: dict[int, float] = {}
        self.wrap_columns: set[int] = set()
        self.first_header: int | None = None
        self.first_table: tuple[int, int, int] | None = None  # (fila encabezado, última fila, columnas)
        self.max_columns = 5
        self._cap = WRAP_LIMIT
        self.title, self.subtitle, self.meta = title, subtitle, meta

    def banner(self, columns: int):
        ws = self.ws
        self.max_columns = max(self.max_columns, columns)
        span = self.max_columns
        ws.cell(1, 1, f"HYDROLAB · HYDROPAMPLONA AI  |  {self.title.upper()}").font = TITLE_FONT
        ws.cell(2, 1, safe(self.subtitle)).font = SUB_FONT
        meta = self.meta
        ws.cell(3, 1, f"{meta['ubicacion']}  ·  Escenario {meta['id']}  ·  Generado {meta['generado']}  ·  "
                      f"Versión {meta.get('version') or '—'} ({(meta.get('commit') or 'local')[:7]})").font = META_FONT
        for r, fill in ((1, FILL_TITLE), (2, FILL_SUB), (3, FILL_SUB)):
            for c in range(1, span + 1):
                ws.cell(r, c).fill = fill
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=span)
            ws.cell(r, 1).alignment = Alignment(vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 26
        ws.row_dimensions[2].height = 30 if len(self.subtitle) > 110 else 18
        ws.row_dimensions[3].height = 28
        self.row = 5

    def section(self, text: str):
        cell = self.ws.cell(self.row, 1, safe(text))
        cell.font = SECTION_FONT
        self.row += 1

    def note(self, text: str, columns: int | None = None):
        span = columns or self.max_columns
        cell = self.ws.cell(self.row, 1, safe(text))
        cell.font = BODY_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        self.ws.merge_cells(start_row=self.row, start_column=1, end_row=self.row, end_column=span)
        lines = max(1, math.ceil(len(text) / max(40, sum(self.widths.get(c, 14) for c in range(1, span + 1)) * 1.1)))
        self.ws.row_dimensions[self.row].height = 15 * lines + 2
        self.row += 1

    def table(self, headers: list, rows: list[list], formats: list | None = None, totals: list | None = None,
              autofilter: bool = True) -> tuple[int, int]:
        """headers: textos (con la unidad entre paréntesis). Devuelve (fila encabezado, última fila de datos)."""
        ws = self.ws
        formats = formats or [None] * len(headers)
        head = self.row
        # Solo la tabla principal fija anchos amplios; en las secundarias el texto largo se reparte en líneas.
        self._cap = WRAP_LIMIT if self.first_header is None else 34
        for c, label in enumerate(headers, 1):
            cell = ws.cell(head, c, safe(label))
            cell.font, cell.fill, cell.border = HEAD_FONT, FILL_HEAD, BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            self._measure(c, str(label), header=True)
        longest_header = max((len(str(h)) for h in headers), default=0)
        ws.row_dimensions[head].height = 30 if longest_header > 18 else 20
        r = head
        for index, values in enumerate(rows):
            r = head + 1 + index
            for c, value in enumerate(values, 1):
                cell = ws.cell(r, c, safe(value))
                cell.font, cell.border = BODY_FONT, BORDER
                if index % 2 == 0:
                    cell.fill = FILL_ALT
                fmt = formats[c - 1] if c - 1 < len(formats) else None
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    cell.number_format = fmt or (NUM if isinstance(value, float) else INT)
                    cell.alignment = Alignment(horizontal="right", vertical="top")
                    self._measure(c, self._display(value, cell.number_format))
                else:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
                    self._measure(c, "" if value is None else str(value))
        last = r
        if totals:
            r = last + 1
            for c, value in enumerate(totals, 1):
                # Los totales son fórmulas generadas aquí (SUM sobre la tabla), nunca texto del usuario.
                trusted = isinstance(value, str) and value.startswith("=SUM(")
                cell = ws.cell(r, c, value if trusted else safe(value))
                cell.font, cell.fill, cell.border = TOTAL_FONT, FILL_TOTAL, BORDER
                fmt = formats[c - 1] if c - 1 < len(formats) else None
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    cell.number_format = fmt or NUM
                elif isinstance(value, str) and value.startswith("=") and fmt:
                    cell.number_format = fmt
                self._measure(c, str(value if not (isinstance(value, str) and value.startswith("=")) else "0000000.000"))
            self.row = r + 2
        else:
            self.row = last + 2
        if self.first_header is None:
            self.first_header = head
            self.first_table = (head, last, len(headers))
            if autofilter and rows:
                ws.auto_filter.ref = f"A{head}:{get_column_letter(len(headers))}{last}"
        self.max_columns = max(self.max_columns, len(headers))
        return head, last

    def keyvalue(self, rows: list[tuple], headers=("Parámetro", "Símbolo", "Valor", "Unidad", "Fuente / campo")):
        """Filas (nombre, símbolo, valor, unidad, fuente, formato opcional)."""
        formats = []
        data = []
        for row in rows:
            name, symbol, value, unit, source, *fmt = (*row, None)[:6] if len(row) < 6 else row
            data.append([name, symbol, value, unit, source])
            formats.append(fmt[0] if fmt else None)
        head, last = self.table(list(headers), data, autofilter=False)
        for offset, fmt in enumerate(formats):
            if fmt:
                self.ws.cell(head + 1 + offset, 3).number_format = fmt
        return head, last

    def not_executed(self, reason: str):
        self.section("Módulo no ejecutado")
        self.table(["Estado", "Motivo"], [["No ejecutado", reason or "Sin datos para este módulo."]], autofilter=False)
        self.note("No se generan valores de sustitución: la hoja queda vacía de resultados a propósito.")

    @staticmethod
    def _display(value, fmt: str) -> str:
        try:
            if fmt == PCT:
                return f"{value * 100:,.2f}%"
            if fmt == SCI:
                return f"{value:.3e}"
            decimals = fmt.split(".")[1].count("0") if "." in fmt else 0
            return f"{value:,.{decimals}f}"
        except (ValueError, TypeError, IndexError):
            return str(value)

    def _measure(self, column: int, text: str, header: bool = False):
        longest = max((len(part) for part in text.split("\n")), default=0)
        if header:
            longest = min(longest, 22)  # los encabezados largos se ajustan en dos líneas
        if longest > self._cap:
            self.wrap_columns.add(column)
            longest = self._cap
        self.widths[column] = max(self.widths.get(column, 8), longest * 1.12 + 3)

    def finish(self, landscape: bool | None = None):
        ws = self.ws
        for column, width in self.widths.items():
            ws.column_dimensions[get_column_letter(column)].width = min(max(width, 10), 75)
        widths = {c: ws.column_dimensions[get_column_letter(c)].width or 10 for c in range(1, ws.max_column + 1)}
        merged = {r.min_row for r in ws.merged_cells.ranges}
        for row in ws.iter_rows(min_row=5):
            lines_needed = 1
            for cell in row:
                if isinstance(cell.value, str) and cell.row not in merged and not cell.value.startswith("=SUM("):
                    chars = max(1.0, (widths.get(cell.column, 10) - 1.5) / 1.1)
                    lines = sum(max(1, math.ceil(len(part) / chars)) for part in cell.value.split("\n"))
                    if lines > 1:
                        cell.alignment = Alignment(wrap_text=True, vertical="top",
                                                   horizontal=cell.alignment.horizontal)
                    lines_needed = max(lines_needed, lines)
            if lines_needed > 1:
                current = ws.row_dimensions[row[0].row].height or 15
                ws.row_dimensions[row[0].row].height = max(current, 13.5 * lines_needed + 3)
        if self.first_header:
            ws.freeze_panes = f"A{self.first_header + 1}"
            ws.print_title_rows = f"{self.first_header}:{self.first_header}"
        ws.page_setup.orientation = "landscape" if (landscape if landscape is not None else self.max_columns > 5) else "portrait"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_options.horizontalCentered = True
        ws.page_margins.left = ws.page_margins.right = 0.4
        ws.oddFooter.center.text = "HydroLab · HydroPamplona AI — &A — página &P de &N"
        ws.print_area = f"A1:{get_column_letter(max(self.max_columns, max(self.widths, default=1)))}{max(ws.max_row, 3)}"
        ws.sheet_view.showGridLines = False


def _chart_style(chart, title: str, x_title: str, y_title: str, width=18, height=9):
    chart.title = title
    chart.x_axis.title = x_title
    chart.y_axis.title = y_title
    chart.width, chart.height = width, height
    chart.legend.position = "b"
    # Ejes visibles (openpyxl ≥ 3.1 los oculta por defecto).
    for axis in (chart.x_axis, chart.y_axis):
        if hasattr(axis, "delete"):
            axis.delete = False
    return chart


def _anchor(writer: SheetWriter, column_offset: int = 2) -> str:
    return f"{get_column_letter(writer.max_columns + column_offset)}5"


# --------------------------------------------------------------------------------------------
def build_workbook(snapshot: dict, attachments: list[str] | None = None) -> bytes:
    book = Workbook()
    book.remove(book.active)
    meta = snapshot["meta"]
    modules = snapshot["modulos"]
    entries = snapshot["entradas"]
    rational = snapshot["escorrentia"]["rational"]
    scs = snapshot["escorrentia"]["scs_cn"]
    composition = snapshot.get("composicion") or {}
    flood = snapshot.get("crecida")
    rain = snapshot.get("precipitacion")
    stations = snapshot.get("estaciones") or {}
    catchment = snapshot.get("cuenca")
    simulation = snapshot.get("simulacion")
    P = entries["precipitation_mm"]

    def sheet(name, title, subtitle, columns=5):
        writer = SheetWriter(book, name, title, subtitle, meta)
        writer.banner(columns)
        return writer

    def reason(key):
        return modules.get(key, {}).get("motivo", "")

    # 00 Resumen -------------------------------------------------------------------------------
    w = sheet("00 Resumen", "Resumen hidrológico",
              f"{meta['titulo']} · {meta['estado_datos']}. Todas las hojas pertenecen al escenario {meta['id']}.")
    peak_flood = flood["flood"]["peak_m3_s"] if flood else None
    head, last = w.table(["Indicador", "Unidad", "Racional", "SCS-CN", "Nota"], [
        ["Área", "km²", entries["area_km2"], entries["area_km2"], "Área de drenaje del escenario"],
        ["Precipitación", "mm", P, P, "Lluvia total del evento"],
        ["Intensidad", "mm/h", entries["intensity_mm_h"], entries["intensity_mm_h"], ""],
        ["Lámina escurrida", "mm", rational["runoff_mm"], scs["runoff_mm"], "Métodos independientes"],
        ["Pérdidas hidrológicas", "mm", rational["losses_mm"], scs["losses_mm"], "P − lámina"],
        ["Coeficiente de evento Q/P", "—", rational["runoff_mm"] / P if P else 0, scs["runoff_mm"] / P if P else 0, ""],
        ["Caudal pico", "m³/s", rational.get("peak_m3_s"), scs.get("peak_m3_s"), "SCS: hidrograma triangular de un bloque"],
        ["Caudal pico por convolución (HU NRCS)", "m³/s", None, peak_flood,
         "Hidrograma de crecida" if flood else "No calculado"],
        ["Volumen escurrido", "m³", rational["volume_m3"], scs["volume_m3"], "Lámina × área"],
        ["Método activo", "—", meta["metodo_activo"], None, "Seleccionado en la aplicación"],
        ["Estado de los datos", "—", meta["estado_datos"], None, ""],
    ])
    w.section("Módulos incluidos en la exportación")
    w.table(["Módulo", "Estado", "Motivo / observación"],
            [[m["nombre"], m["estado"] if m["incluido"] else "No seleccionado", m["motivo"]] for m in modules.values()],
            autofilter=False)
    if snapshot.get("advertencias"):
        w.section("Advertencias")
        w.table(["N.º", "Advertencia"], [[i + 1, text] for i, text in enumerate(snapshot["advertencias"])], autofilter=False)
    w.finish()
    _summary_chart(w, rational, scs, P, entries["area_km2"])

    # 01 Parámetros ----------------------------------------------------------------------------
    w = sheet("01 Parámetros", "Datos de entrada", "Valores exactos del motor, con símbolo, unidad y campo de origen.")
    moisture = {"dry": "seca (AMC I)", "normal": "normal (AMC II)", "wet": "húmeda (AMC III)"}
    w.keyvalue([
        ("Área de drenaje", "A", entries["area_km2"], "km²", "area_km2", NUM4),
        ("Precipitación del evento", "P", P, "mm", "precipitation_mm", NUM4),
        ("Intensidad de diseño", "i", entries["intensity_mm_h"], "mm/h", "intensity_mm_h", NUM4),
        ("Duración de la lluvia", "D", entries.get("duration_minutes"), "min", "duration_minutes", NUM4),
        ("Tiempo de concentración", "Tc", entries.get("concentration_minutes"), "min", "concentration_minutes", NUM4),
        ("Coeficiente de escorrentía del resto", "C", entries["runoff_coefficient"], "—", "runoff_coefficient", NUM4),
        ("Número de curva del resto", "CN", entries["curve_number"], "—", "curve_number", NUM4),
        ("Superficie impermeable", "fi", entries.get("impervious_pct", 0), "%", "impervious_pct", NUM2),
        ("Cobertura vegetal", "fv", entries.get("vegetation_pct", 0), "%", "vegetation_pct", NUM2),
        ("C de superficie impermeable", "Ci", entries.get("impervious_coefficient"), "—", "impervious_coefficient", NUM4),
        ("CN de superficie impermeable", "CNi", entries.get("impervious_curve_number"), "—", "impervious_curve_number", NUM4),
        ("C de cobertura vegetal", "Cv", entries.get("vegetation_coefficient"), "—", "vegetation_coefficient", NUM4),
        ("CN de cobertura vegetal", "CNv", entries.get("vegetation_curve_number"), "—", "vegetation_curve_number", NUM4),
        ("Humedad antecedente", "AMC", moisture.get(entries.get("moisture"), entries.get("moisture")), "—", "moisture"),
        ("Relación de abstracción inicial", "λ = Ia/S", entries.get("initial_abstraction_ratio"), "—", "initial_abstraction_ratio", NUM4),
        ("Distribución temporal de la tormenta", "—", {"idf": "Bloques alternos (IDF)", "triangular": "Hietograma triangular (Yen y Chow, 1980)"}.get((snapshot.get("tormenta") or {}).get("mode"), "Bloque uniforme"), "—", "design.mode"),
        ("Período de retorno", "T", (snapshot.get("tormenta") or {}).get("return_period_years"), "años", "design.return_period_years", NUM2),
        ("Método activo", "—", meta["metodo_activo"], "—", "method"),
    ])
    w.finish()

    # 02 Coberturas ----------------------------------------------------------------------------
    w = sheet("02 Coberturas", "Composición hidrológica del suelo",
              "Ponderación por área de C y CN (promedio ponderado) tal como la calcula el backend.", 7)
    fi, fv = entries.get("impervious_pct", 0) / 100, entries.get("vegetation_pct", 0) / 100
    fr = max(0.0, 1 - fi - fv)
    area = entries["area_km2"]
    rows = [
        ["Superficie impermeable", fi, fi * area, entries.get("impervious_coefficient"), entries.get("impervious_curve_number")],
        ["Cobertura vegetal", fv, fv * area, entries.get("vegetation_coefficient"), entries.get("vegetation_curve_number")],
        ["Resto de la cuenca", fr, fr * area, entries["runoff_coefficient"], entries["curve_number"]],
    ]
    for row in rows:
        row += [row[1] * row[3], row[1] * row[4]]
    head, last = w.table(["Cobertura", "Fracción del área", "Área (km²)", "C", "CN", "Aporte a C_eq", "Aporte a CN_eq"],
                         rows, [None, PCT, NUM4, NUM4, NUM2, NUM4, NUM2],
                         totals=["TOTAL", "=SUM(B6:B8)", "=SUM(C6:C8)", None, None, "=SUM(F6:F8)", "=SUM(G6:G8)"])
    w.section("Valores equivalentes del backend")
    w.keyvalue([
        ("C equivalente", "C_eq", composition.get("effective_coefficient"), "—", "composition.effective_coefficient", NUM4),
        ("CN equivalente", "CN_eq", composition.get("effective_curve_number"), "—", "composition.effective_curve_number", NUM4),
        ("Fracción del resto", "fr", composition.get("remainder_pct"), "%", "composition.remainder_pct", NUM2),
    ])
    w.finish()
    pie = PieChart()
    pie.title = "Distribución de coberturas"
    pie.add_data(Reference(w.ws, min_col=2, min_row=head, max_row=last), titles_from_data=True)
    pie.set_categories(Reference(w.ws, min_col=1, min_row=head + 1, max_row=last))
    pie.width, pie.height = 13, 8
    w.ws.add_chart(pie, _anchor(w))

    # 03 Resultados ----------------------------------------------------------------------------
    w = sheet("03 Resultados", "Método racional y SCS-CN",
              "Resultados completos de ambos métodos con precisión original; el redondeo es solo de formato.")
    rb, sb = rational["water_balance"], scs["water_balance"]
    head, last = w.table(["Magnitud", "Unidad", "Racional", "SCS-CN", "Campo / observación"], [
        ["Coeficiente aplicado C", "—", rational.get("coefficient"), None, "rational.coefficient"],
        ["CN de entrada (compuesto)", "—", None, scs.get("input_cn"), "scs_cn.input_cn"],
        ["CN ajustado por humedad", "—", None, scs.get("adjusted_cn"), "scs_cn.adjusted_cn"],
        ["Retención potencial S", "mm", None, scs.get("retention_mm"), "S = 25 400/CN − 254"],
        ["Relación λ", "—", None, scs.get("initial_abstraction_ratio"), "Ia = λ·S"],
        ["Abstracción inicial Ia", "mm", None, scs.get("initial_abstraction_mm"), "scs_cn.initial_abstraction_mm"],
        ["Abstracción inicial usada", "mm", None, scs.get("initial_abstraction_used_mm"), "min(Ia, P)"],
        ["Retención real F", "mm", None, scs.get("actual_retention_mm"), "Pérdida continua"],
        ["Lámina escurrida Q", "mm", rational["runoff_mm"], scs["runoff_mm"], "runoff_mm"],
        ["Pérdidas hidrológicas", "mm", rational["losses_mm"], scs["losses_mm"], "losses_mm"],
        ["Volumen de precipitación", "m³", rb["precipitation_m3"], sb["precipitation_m3"], "P·A·1000"],
        ["Volumen de escorrentía", "m³", rational["volume_m3"], scs["volume_m3"], "volume_m3"],
        ["Caudal pico", "m³/s", rational.get("peak_m3_s"), scs.get("peak_m3_s"), "peak_m3_s"],
        ["Tiempo al pico tp", "h", None, scs.get("unit_hydrograph_peak_time_h"), "tp = D/2 + 0,6·Tc"],
        ["Fracción Q/P", "—", rational["runoff_mm"] / P if P else 0, scs["runoff_mm"] / P if P else 0, "Coeficiente de evento"],
        ["Residuo del balance", "m³", rb["residual_m3"], sb["residual_m3"], "Entradas − salidas − ΔS"],
        ["Error relativo del balance", "—", rb["relative_error"], sb["relative_error"], "Conservación del volumen"],
        ["Balance dentro de tolerancia", "—", "Sí" if rb["within_tolerance"] else "No", "Sí" if sb["within_tolerance"] else "No", ""],
        ["D ≥ Tc", "—", "Sí" if rational.get("duration_at_least_tc") else "No", None, "Hipótesis del método racional"],
        ["Área ≤ 0,8 km² (HEC-22)", "—", "Sí" if rational.get("within_fhwa_recommended_area") else "No", None, "Aplicabilidad"],
    ], [None, None, NUM4, NUM4, None])
    for r in (head + 16, head + 17):
        for c in (3, 4):
            w.ws.cell(r, c).number_format = SCI
    w.section("Ecuaciones empleadas")
    w.table(["Método", "Ecuación", "Variables y unidades"], [
        ["Racional (lámina)", "Q = C·P", "Q, P en mm; C adimensional"],
        ["Racional (pico)", "Qp = C·i·A / 3,6", "Qp en m³/s; i en mm/h; A en km²"],
        ["SCS-CN (retención)", "S = 25 400 / CN − 254", "S en mm"],
        ["SCS-CN (lámina)", "Q = (P − Ia)² / (P − Ia + S) si P > Ia; 0 en otro caso", "Ia = λ·S; mm"],
        ["SCS-CN (humedad)", "CN_I = 4,2·CN / (10 − 0,058·CN); CN_III = 23·CN / (10 + 0,13·CN)", "Ajuste por AMC (NEH 630, cap. 10)"],
        ["Hidrograma triangular", "qp = 0,208·A·Q / tp", "qp en m³/s; A en km²; Q en mm; tp en h"],
        ["Volumen", "V = Q·A·1000", "V en m³; Q en mm; A en km²"],
        ["Balance", "R = P·A − (V + pérdidas) − ΔS", "Residuo en m³"],
    ], autofilter=False)
    w.section("Advertencias de aplicabilidad")
    w.table(["Método", "Advertencia"], [["Racional", t] for t in rational.get("warnings") or []]
            + [["SCS-CN", t] for t in scs.get("warnings") or []] or [["—", "Sin advertencias del motor."]], autofilter=False)
    w.finish()
    chart = _chart_style(BarChart(), "Lámina, pérdidas y precipitación por método", "Magnitud", "mm")
    chart.add_data(Reference(w.ws, min_col=3, max_col=4, min_row=head + 9, max_row=head + 10), titles_from_data=False)
    chart.set_categories(Reference(w.ws, min_col=1, min_row=head + 9, max_row=head + 10))
    from openpyxl.chart.series import SeriesLabel
    chart.series[0].tx = SeriesLabel(v="Racional")
    chart.series[1].tx = SeriesLabel(v="SCS-CN")
    w.ws.add_chart(chart, _anchor(w))

    # 04 Estaciones ----------------------------------------------------------------------------
    w = sheet("04 Estaciones", "Estaciones y registros", stations.get("fuente") or "Registros meteorológicos cargados.", 6)
    records = stations.get("registros") or []
    if records:
        provenance = "Sintético (demostración)" if stations.get("sinteticas") else (stations.get("fuente") or "Archivo cargado")
        w.table(["ID estación", "Longitud (°)", "Latitud (°)", "Lluvia (mm)", "Fecha y hora", "Procedencia"],
                [[r.get("id"), r.get("longitude"), r.get("latitude"), r.get("precipitation_mm"), r.get("timestamp") or "—", provenance]
                 for r in records], [None, "0.000000", "0.000000", NUM2, None, None])
    else:
        w.not_executed(reason("estaciones"))
    w.finish()

    # 05 Thiessen ------------------------------------------------------------------------------
    w = sheet("05 Thiessen", "Precipitación por polígonos de Thiessen",
              "Áreas y pesos sin redondear del motor; la media ponderada es Σ(Pᵢ·Aᵢ)/ΣAᵢ.", 10)
    if rain:
        located = {s["id"]: s for s in stations.get("actuales") or []}
        rows = []
        for row in rain["thiessen_areas"]:
            st = located.get(row["station_id"], {})
            rows.append([row["station_id"], st.get("latitude"), st.get("longitude"), st.get("timestamp") or "—",
                         row["precipitation_mm"], row["area_km2"], row["weight"], row["weight"],
                         row["precipitation_mm"] * row["area_km2"], row["contribution_mm"]])
        n = len(rows)
        head, last = w.table(["Estación", "Latitud (°)", "Longitud (°)", "Fecha", "Precipitación Pᵢ (mm)", "Área de influencia Aᵢ (km²)",
                              "Peso relativo", "Peso (%)", "Pᵢ·Aᵢ (mm·km²)", "Aporte ponderado (mm)"], rows,
                             [None, "0.000000", "0.000000", None, NUM2, NUM4, "0.000000", PCT, NUM, NUM],
                             totals=["TOTAL", None, None, None, None, f"=SUM(F6:F{5 + n})", f"=SUM(G6:G{5 + n})",
                                     f"=SUM(H6:H{5 + n})", f"=SUM(I6:I{5 + n})", f"=SUM(J6:J{5 + n})"])
        w.section("Comparación de métodos de precipitación media")
        cmp_head, _ = w.table(["Método", "Precipitación media (mm)", "Observación"], [
            ["Aritmético", rain["arithmetic_mm"], "Promedio simple de estaciones"],
            ["Thiessen", rain["thiessen_mm"], "Σ(Pᵢ·Aᵢ)/A"],
            ["Isoyetas (IDW)", rain["isohyet_mm"], f"IDW potencia {rain['idw_power']}"],
        ], [None, NUM, None], autofilter=False)
        part = rain["partition_checks"]["thiessen"]
        w.keyvalue([
            ("Área total de la partición", "A", rain["area_km2"], "km²", rain.get("area_source"), NUM4),
            ("Unión de polígonos", "—", part["union_area_km2"], "km²", "partition_checks.thiessen", NUM4),
            ("Suma de áreas", "ΣAᵢ", part["area_sum_km2"], "km²", "partition_checks.thiessen", NUM4),
            ("Diferencia simétrica", "—", part["symmetric_difference_km2"], "km²", "Tolerancia " + f"{part['tolerance_km2']:.3e}", SCI),
            ("Proyección de áreas", "—", rain.get("area_projection"), "—", "area_projection"),
        ])
        w.finish()
        chart = _chart_style(BarChart(), "Comparación de métodos de precipitación", "Método", "Precipitación media (mm)", 14, 8)
        chart.add_data(Reference(w.ws, min_col=2, min_row=cmp_head, max_row=cmp_head + 3), titles_from_data=True)
        chart.set_categories(Reference(w.ws, min_col=1, min_row=cmp_head + 1, max_row=cmp_head + 3))
        w.ws.add_chart(chart, _anchor(w))
    else:
        w.not_executed(reason("thiessen"))
        w.finish()

    # 06 Isoyetas ------------------------------------------------------------------------------
    w = sheet("06 Isoyetas", "Precipitación por isoyetas",
              "Franjas entre isoyetas de la superficie IDW; media = Σ(P̄ⱼ·Aⱼ)/ΣAⱼ.", 9)
    if rain:
        rows = [[f"F-{k + 1:02d}", row["lower_mm"], row["upper_mm"], row["representative_mm"], row["area_km2"], row["weight"],
                 row["weight"], row["representative_mm"] * row["area_km2"], row["contribution_mm"]]
                for k, row in enumerate(rain["isohyet_areas"])]
        n = len(rows)
        w.table(["Franja", "Isoyeta inferior (mm)", "Isoyeta superior (mm)", "Precipitación representativa (mm)", "Área entre isoyetas (km²)",
                 "Peso relativo", "Peso (%)", "P̄ⱼ·Aⱼ (mm·km²)", "Aporte ponderado (mm)"], rows,
                [None, NUM2, NUM2, NUM2, NUM4, "0.000000", PCT, NUM, NUM],
                totals=["TOTAL", None, None, None, f"=SUM(E6:E{5 + n})", f"=SUM(F6:F{5 + n})", f"=SUM(G6:G{5 + n})",
                        f"=SUM(H6:H{5 + n})", f"=SUM(I6:I{5 + n})"])
        grid = rain.get("grid") or {}
        part = rain["partition_checks"]["isohyets"]
        w.section("Parámetros de interpolación y verificación")
        w.keyvalue([
            ("Método de interpolación", "—", "Distancia inversa ponderada (IDW)", "—", "science.precipitation"),
            ("Potencia IDW", "p", rain["idw_power"], "—", "idw_power", NUM2),
            ("Resolución de la malla", "Δ", rain["grid_cell_size_m"], "m", "grid_cell_size_m", NUM2),
            ("Columnas × filas", "—", f"{grid.get('columns')} × {grid.get('rows')}", "—", "grid"),
            ("Paso en x / y", "dx, dy", f"{grid.get('dx_m', 0):.2f} / {grid.get('dy_m', 0):.2f}", "m", "grid"),
            ("Área cubierta por las franjas", "ΣAⱼ", part["area_sum_km2"], "km²", "partition_checks.isohyets", NUM4),
            ("Área de la cuenca", "A", part["union_area_km2"], "km²", "partition_checks.isohyets", NUM4),
            ("Diferencia simétrica", "—", part["symmetric_difference_km2"], "km²", f"Tolerancia {part['tolerance_km2']:.3e}", SCI),
            ("Precipitación media aritmética", "P̄", rain["arithmetic_mm"], "mm", "arithmetic_mm", NUM),
            ("Precipitación media por Thiessen", "P_T", rain["thiessen_mm"], "mm", "thiessen_mm", NUM),
            ("Precipitación media por isoyetas", "P_I", rain["isohyet_mm"], "mm", "isohyet_mm", NUM),
        ])
    else:
        w.not_executed(reason("isoyetas"))
    w.finish()

    # 07 Hidrograma ----------------------------------------------------------------------------
    w = sheet("07 Hidrograma", "Serie temporal de crecida",
              "Cada fila es un intervalo [t_ini, t_fin]; el caudal corresponde al final del intervalo (convolución discreta).", 12)
    if flood:
        f = flood["flood"]
        dt = flood["dt_min"]
        rows = []
        cum_rain = cum_excess = volume = 0.0
        for j in range(1, len(f["times_min"])):
            k = j - 1
            r = f["rain_mm"][k] if k < len(f["rain_mm"]) else 0.0
            e = f["excess_mm"][k] if k < len(f["excess_mm"]) else 0.0
            loss = f["losses_mm"][k] if k < len(f["losses_mm"]) else 0.0
            cum_rain += r
            cum_excess += e
            q0, q1 = f["flow_m3_s"][j - 1], f["flow_m3_s"][j]
            volume += (q0 + q1) / 2 * dt * 60
            rows.append([f["times_min"][j - 1], f["times_min"][j], dt, r, cum_rain, r / dt * 60, loss, e, cum_excess, q1, volume])
        head, last = w.table(["t inicial (min)", "t final (min)", "Δt (min)", "Lluvia del intervalo (mm)", "Lluvia acumulada (mm)",
                              "Intensidad (mm/h)", "Pérdidas (mm)", "Exceso (mm)", "Escorrentía acumulada (mm)",
                              "Caudal Q (m³/s)", "Volumen acumulado (m³)"], rows,
                             [NUM2, NUM2, NUM2, NUM4, NUM4, NUM2, NUM4, NUM4, NUM4, NUM4, NUM2])
        w.note("El volumen acumulado integra el hidrograma por trapecios; el total coincide con el volumen de exceso "
               f"({f['excess_volume_m3']:,.2f} m³; error de conservación {f['volume_error_pct']:.4f} %).")
        w.finish()
        combo = _chart_style(BarChart(), "Hietograma e hidrograma", "t final (min)", "Lluvia y exceso (mm)", 22, 11)
        combo.add_data(Reference(w.ws, min_col=4, min_row=head, max_row=last), titles_from_data=True)
        combo.add_data(Reference(w.ws, min_col=8, min_row=head, max_row=last), titles_from_data=True)
        combo.set_categories(Reference(w.ws, min_col=2, min_row=head + 1, max_row=last))
        line = LineChart()
        line.add_data(Reference(w.ws, min_col=10, min_row=head, max_row=last), titles_from_data=True)
        line.y_axis.axId = 200
        line.y_axis.title = "Caudal (m³/s)"
        line.y_axis.crosses = "max"
        combo += line
        w.ws.add_chart(combo, _anchor(w))
        mass = _chart_style(LineChart(), "Curva masa de precipitación y escorrentía", "t final (min)", "Acumulado (mm)", 22, 9)
        mass.add_data(Reference(w.ws, min_col=5, min_row=head, max_row=last), titles_from_data=True)
        mass.add_data(Reference(w.ws, min_col=9, min_row=head, max_row=last), titles_from_data=True)
        mass.set_categories(Reference(w.ws, min_col=2, min_row=head + 1, max_row=last))
        w.ws.add_chart(mass, f"{get_column_letter(w.max_columns + 2)}29")
        hydro = _chart_style(LineChart(), "Hidrograma de crecida", "t final (min)", "Caudal (m³/s)", 22, 9)
        hydro.add_data(Reference(w.ws, min_col=10, min_row=head, max_row=last), titles_from_data=True)
        hydro.set_categories(Reference(w.ws, min_col=2, min_row=head + 1, max_row=last))
        w.ws.add_chart(hydro, f"{get_column_letter(w.max_columns + 2)}49")
    else:
        w.not_executed(reason("hidrograma"))
        w.finish()

    # 08 Crecida NRCS --------------------------------------------------------------------------
    w = sheet("08 Crecida NRCS", "Tormenta de diseño, IDF e hidrograma unitario",
              "Parámetros de la convolución y de la tormenta; los coeficientes IDF de ejemplo no corresponden a una estación.")
    if flood:
        f, uh, storm, rat = flood["flood"], flood["flood"]["unit_hydrograph"], flood["storm"], flood["rational"]
        idf = storm.get("idf") or {}
        w.keyvalue([
            ("Distribución temporal", "—", {"bloques_alternos": "Bloques alternos (IDF)", "triangular": "Triangular (Yen y Chow, 1980)"}.get(storm["mode"], "Bloque uniforme"), "—", "storm.mode"),
            ("Paso de cálculo", "Δt", flood["dt_min"], "min", "dt_min", NUM4),
            ("Paso recomendado (0,133·Tc)", "Δt_r", f["recommended_dt_min"], "min", "flood.recommended_dt_min", NUM4),
            ("Lluvia total de la tormenta", "P", storm["total_mm"], "mm", "storm.total_mm", NUM4),
            ("Tiempo de retardo", "tlag", uh["lag_h"], "h", "unit_hydrograph.lag_h", NUM4),
            ("Tiempo al pico del HU", "tp", uh["tp_h"], "h", "unit_hydrograph.tp_h", NUM4),
            ("Pico del HU", "qp", uh["qp_m3_s_mm"], "m³/s/mm", "unit_hydrograph.qp_m3_s_mm", NUM4),
            ("Escala de volumen del HU", "—", uh["volume_scale"], "—", "unit_hydrograph.volume_scale", "0.000000"),
            ("CN ajustado", "CN", f["curve_number"]["adjusted_cn"], "—", "flood.curve_number.adjusted_cn", NUM2),
            ("Caudal pico por convolución", "Qp", f["peak_m3_s"], "m³/s", "flood.peak_m3_s", NUM4),
            ("Tiempo al pico", "tpk", f["time_to_peak_min"], "min", "flood.time_to_peak_min", NUM2),
            ("Volumen del hidrograma", "V", f["volume_m3"], "m³", "flood.volume_m3", NUM2),
            ("Volumen de exceso", "Ve", f["excess_volume_m3"], "m³", "flood.excess_volume_m3", NUM2),
            ("Error de conservación de volumen", "—", f["volume_error_pct"], "%", "flood.volume_error_pct", "0.000000"),
            ("Coeficiente racional", "C", rat["coefficient"], "—", "rational.coefficient", NUM4),
            ("Factor de frecuencia HEC-22", "Cf", rat["frequency_factor"], "—", "rational.frequency_factor", NUM4),
            ("C·Cf (máx. 1)", "C'", rat["adjusted_coefficient"], "—", "rational.adjusted_coefficient", NUM4),
            ("Intensidad del método racional", "i", rat["intensity_mm_h"], "mm/h", rat["intensity_source"], NUM2),
            ("Pico racional", "Qp_r", rat["peak_m3_s"], "m³/s", "rational.peak_m3_s", NUM4),
            ("Período de retorno", "T", rat["return_period_years"], "años", "return_period_years", NUM2),
            ("IDF · K", "K", idf.get("k"), "—", "storm.idf.k", NUM4),
            ("IDF · m", "m", idf.get("m"), "—", "storm.idf.m", NUM4),
            ("IDF · c", "c", idf.get("c"), "min", "storm.idf.c", NUM4),
            ("IDF · n", "n", idf.get("n"), "—", "storm.idf.n", NUM4),
            ("Intensidad IDF para D", "i(D)", idf.get("intensity_for_duration_mm_h"), "mm/h", "storm.idf.intensity_for_duration_mm_h", NUM2),
        ])
        if idf:
            w.section("Curvas IDF: i = K·T^m / (t + c)^n (coeficientes ingresados en la aplicación)")
            periods = [2, 5, 10, 25, 50, 100]
            durations = [5, 10, 15, 20, 30, 45, 60, 90, 120, 180]
            rows = [[t] + [idf["k"] * T ** idf["m"] / (t + idf["c"]) ** idf["n"] for T in periods] for t in durations]
            head, last = w.table(["Duración (min)"] + [f"T = {T} años (mm/h)" for T in periods], rows,
                                 [INT] + [NUM2] * len(periods), autofilter=False)
            idf_head, idf_last = head, last
        w.section("Hietograma de diseño")
        storm_head, storm_last = w.table(["Bloque", "t inicial (min)", "t final (min)", "Lluvia (mm)", "Intensidad (mm/h)"],
                                         [[k + 1, k * storm["dt_min"], (k + 1) * storm["dt_min"], r, r / storm["dt_min"] * 60]
                                          for k, r in enumerate(storm["rain_mm"])], [INT, NUM2, NUM2, NUM4, NUM2], autofilter=False)
        w.finish()
        hyeto = _chart_style(BarChart(), "Hietograma de diseño", "Bloque", "Lluvia (mm)", 16, 8)
        hyeto.add_data(Reference(w.ws, min_col=4, min_row=storm_head, max_row=storm_last), titles_from_data=True)
        hyeto.set_categories(Reference(w.ws, min_col=1, min_row=storm_head + 1, max_row=storm_last))
        w.ws.add_chart(hyeto, _anchor(w))
        if idf:
            curves = _chart_style(LineChart(), "Curvas IDF", "Duración (min)", "Intensidad (mm/h)", 16, 9)
            curves.add_data(Reference(w.ws, min_col=2, max_col=7, min_row=idf_head, max_row=idf_last), titles_from_data=True)
            curves.set_categories(Reference(w.ws, min_col=1, min_row=idf_head + 1, max_row=idf_last))
            w.ws.add_chart(curves, f"{get_column_letter(w.max_columns + 2)}23")
    else:
        w.not_executed(reason("crecida"))
        w.finish()

    # 09 HU ordenadas --------------------------------------------------------------------------
    w = sheet("09 HU ordenadas", "Ordenadas del hidrograma unitario",
              "Hidrograma unitario adimensional NRCS (NEH 630, tabla 16-1) escalado a 1 mm sobre el área.", 4)
    if flood:
        uh = flood["flood"]["unit_hydrograph"]
        rows = [[k, k * uh["dt_min"], k * uh["dt_min"] / 60 / uh["tp_h"], q] for k, q in enumerate(uh["ordinates_m3_s_mm"])]
        head, last = w.table(["Índice", "Tiempo (min)", "t/tp", "Ordenada (m³/s/mm)"], rows, [INT, NUM2, NUM4, "0.000000"],
                             totals=["Σ·Δt (mm)", None, None, f"=SUM(D6:D{5 + len(rows)})*{uh['dt_min'] * 60}/({entries['area_km2']}*1000)"])
        w.finish()
        chart = _chart_style(LineChart(), "Hidrograma unitario (1 mm)", "Tiempo (min)", "m³/s/mm", 16, 8)
        chart.add_data(Reference(w.ws, min_col=4, min_row=head, max_row=last), titles_from_data=True)
        chart.set_categories(Reference(w.ws, min_col=2, min_row=head + 1, max_row=last))
        w.ws.add_chart(chart, _anchor(w))
    else:
        w.not_executed(reason("crecida"))
        w.finish()

    # 10 Escenarios ----------------------------------------------------------------------------
    w = sheet("10 Escenarios", "Comparación de escenarios", "Una fila por escenario y método, recalculada en el servidor.", 12)
    scenarios = snapshot.get("escenarios") or []
    if scenarios:
        rows = []
        for s in scenarios:
            e = s["entradas"]
            for key, label in (("rational", "Racional"), ("scs_cn", "SCS-CN")):
                v = s[key]
                rows.append([s["nombre"], label, e["impervious_pct"], e["vegetation_pct"], e["precipitation_mm"], e["intensity_mm_h"],
                             v["runoff_mm"], v["runoff_mm"] / e["precipitation_mm"] if e["precipitation_mm"] else 0,
                             v.get("peak_m3_s"), v["volume_m3"], s["composicion"]["effective_coefficient"],
                             s["composicion"]["effective_curve_number"]])
        head, last = w.table(["Escenario", "Método", "Impermeable (%)", "Vegetación (%)", "Lluvia (mm)", "Intensidad (mm/h)",
                              "Escorrentía (mm)", "Q/P", "Pico (m³/s)", "Volumen (m³)", "C_eq", "CN_eq"], rows,
                             [None, None, NUM2, NUM2, NUM2, NUM2, NUM, NUM4, NUM, NUM2, NUM4, NUM2])
        w.finish()
        chart = _chart_style(BarChart(), "Volumen escurrido por escenario y método", "Escenario / método", "Volumen (m³)", 24, 10)
        chart.add_data(Reference(w.ws, min_col=10, min_row=head, max_row=last), titles_from_data=True)
        chart.set_categories(Reference(w.ws, min_col=1, max_col=2, min_row=head + 1, max_row=last))
        w.ws.add_chart(chart, _anchor(w))
    else:
        w.not_executed(reason("escenarios"))
        w.finish()

    # 11 Cuenca y DEM --------------------------------------------------------------------------
    w = sheet("11 Cuenca y DEM", "Cuenca, terreno y morfometría",
              "Delimitación D8 y parámetros morfométricos del módulo backend/morphometry.py.", 6)
    if catchment and catchment.get("morfometria"):
        m = catchment["morfometria"]
        fo, re_, dr, cp, hy = m["forma"], m["relieve"], m["drenaje"], m["cauce_principal"], m["hipsometria"]
        dem = catchment.get("dem") or {}
        w.keyvalue([
            ("Nombre", "—", catchment.get("nombre") or "Cuenca delimitada", "—", "Territorio"),
            ("Salida (latitud)", "φ", catchment["outlet"]["latitude"], "°", "outlet.latitude", "0.000000"),
            ("Salida (longitud)", "λ", catchment["outlet"]["longitude"], "°", "outlet.longitude", "0.000000"),
            ("Modelo de elevación", "—", dem.get("description"), "—", dem.get("source")),
            ("Acondicionamiento", "—", (catchment.get("conditioning") or {}).get("method"), "—", "conditioning"),
            ("CRS de cálculo", "—", catchment.get("crs"), "—", "crs"),
            ("Celdas de la cuenca", "n", catchment["cells"], "—", "cells", INT),
            ("Área", "A", fo["area_km2"], "km²", "forma.area_km2", NUM4),
            ("Perímetro (suavizado)", "P", fo["perimetro_km"], "km", "forma.perimetro_km", NUM4),
            ("Perímetro escalonado", "P_e", fo["perimetro_escalonado_km"], "km", "forma.perimetro_escalonado_km", NUM4),
            ("Longitud axial", "Lb", fo["longitud_axial_km"], "km", "forma.longitud_axial_km", NUM4),
            ("Ancho medio", "B", fo["ancho_medio_km"], "km", "forma.ancho_medio_km", NUM4),
            ("Coeficiente de compacidad", "Kc", fo["coeficiente_compacidad"], "—", fo.get("clase_compacidad") or "", NUM4),
            ("Factor de forma", "Kf", fo["factor_forma"], "—", "A/Lb²", NUM4),
            ("Relación de circularidad", "Rc", fo["relacion_circularidad"], "—", "4πA/P²", NUM4),
            ("Relación de elongación", "Re", fo["relacion_elongacion"], "—", "2√(A/π)/Lb", NUM4),
            ("Rectángulo equivalente L", "L", fo["rectangulo_lado_mayor_km"], "km", "forma", NUM4),
            ("Rectángulo equivalente l", "l", fo["rectangulo_lado_menor_km"], "km", "forma", NUM4),
            ("Cota máxima", "Hmáx", re_["cota_maxima_m"], "m", "relieve", NUM2),
            ("Cota mínima", "Hmín", re_["cota_minima_m"], "m", "relieve", NUM2),
            ("Cota media", "Hmed", re_["cota_media_m"], "m", "relieve", NUM2),
            ("Relieve", "H", re_["relieve_m"], "m", "relieve", NUM2),
            ("Relación de relieve", "Rh", re_["relacion_relieve"], "m/m", "H/Lb", NUM4),
            ("Número de rugosidad", "Rn", re_["numero_rugosidad"], "—", "Dd·H", NUM4),
            ("Pendiente media de la cuenca", "Sc", (catchment.get("morphometry") or {}).get("pendiente_media_cuenca_pct"), "%", "morphometry", NUM2),
            ("Integral hipsométrica", "HI", hy["integral_hipsometrica"], "—", hy.get("etapa") or "", NUM4),
            ("Umbral de cauce", "Au", dr["umbral_km2"], "km²", "drenaje.umbral_km2", NUM4),
            ("Orden de Strahler", "u", dr["orden_maximo"], "—", "drenaje.orden_maximo", INT),
            ("Número de cauces", "ΣN", dr["numero_cauces"], "—", "drenaje.numero_cauces", INT),
            ("Longitud total de cauces", "ΣL", dr["longitud_total_km"], "km", "drenaje", NUM4),
            ("Densidad de drenaje", "Dd", dr["densidad_drenaje_km_km2"], "km/km²", "ΣL/A", NUM4),
            ("Densidad de drenaje con cartografía IGAC", "Dd_IGAC", (dr.get("referencia_cartografica") or {}).get("densidad_drenaje_km_km2"), "km/km²", "Cauces de referencia", NUM4),
            ("Frecuencia de cauces", "Fs", dr["frecuencia_cauces_km2"], "1/km²", "ΣN/A", NUM4),
            ("Relación de bifurcación media", "Rb", dr["relacion_bifurcacion_media"], "—", "Nu/Nu+1", NUM4),
            ("Longitud del cauce principal", "Lc", cp["longitud_km"], "km", "cauce_principal", NUM4),
            ("Desnivel del cauce", "ΔH", cp["desnivel_m"], "m", "cauce_principal", NUM2),
            ("Pendiente media del cauce", "S", cp["pendiente_media_pct"], "%", "ΔH/Lc", NUM4),
            ("Pendiente 10-85", "S10-85", cp["pendiente_10_85_pct"], "%", "cauce_principal", NUM4),
            ("Pendiente de Taylor-Schwarz", "S_TS", cp["pendiente_taylor_schwarz_pct"], "%", "cauce_principal", NUM4),
            ("Sinuosidad", "Si", cp["sinuosidad"], "—", "cauce_principal", NUM4),
        ] + [(f"Tc · {t['name']}", "Tc", t["tc_min"], "min", t["formula"], NUM2)
             for t in (m.get("tiempo_concentracion") or {}).get("methods", [])])
        w.section("Leyes de Horton por orden de Strahler")
        w.table(["Orden", "Número Nu", "Longitud total (km)", "Longitud media (km)", "Rb", "RL"],
                [[r["orden"], r["numero"], r["longitud_total_km"], r["longitud_media_km"], r["relacion_bifurcacion"], r["relacion_longitudes"]]
                 for r in dr["por_orden"]], [INT, INT, NUM4, NUM4, NUM4, NUM4], autofilter=False)
        w.section("Curva hipsométrica")
        hyp_head, hyp_last = w.table(["Altura relativa h/H", "Área relativa sobre la cota a/A", "Cota (m)"],
                                     [[h, a, z] for h, a, z in zip(hy["altura_relativa"], hy["area_relativa_sobre"], hy["cotas_m"])],
                                     [NUM4, NUM4, NUM2], autofilter=False)
        w.section("Perfil longitudinal del cauce principal")
        prof = cp["perfil"]
        prof_head, prof_last = w.table(["Distancia desde la cabecera (km)", "Cota de cálculo (m)", "Cota del DEM (m)"],
                                       [[d, z, r] for d, z, r in zip(prof["distancia_km"], prof["cota_m"], prof["cota_dem_m"])],
                                       [NUM4, NUM2, NUM2], autofilter=False)
        w.note("La red de cauces completa (GeoJSON) y el polígono de la cuenca se entregan como archivos complementarios en el paquete ZIP.")
        w.finish()
        sc = ScatterChart()
        _chart_style(sc, "Curva hipsométrica", "a/A", "h/H", 13, 9)
        series = Series(Reference(w.ws, min_col=1, min_row=hyp_head + 1, max_row=hyp_last),
                        Reference(w.ws, min_col=2, min_row=hyp_head + 1, max_row=hyp_last), title="Curva hipsométrica")
        sc.series.append(series)
        sc.style = 13
        w.ws.add_chart(sc, _anchor(w))
        pf = ScatterChart()
        _chart_style(pf, "Perfil del cauce principal", "Distancia (km)", "Cota (m)", 16, 9)
        pf.series.append(Series(Reference(w.ws, min_col=2, min_row=prof_head + 1, max_row=prof_last),
                                Reference(w.ws, min_col=1, min_row=prof_head + 1, max_row=prof_last), title="Cota de cálculo"))
        w.ws.add_chart(pf, f"{get_column_letter(w.max_columns + 2)}25")
    else:
        w.not_executed(reason("cuenca"))
        w.finish()

    # 12 Validación ----------------------------------------------------------------------------
    w = sheet("12 Validación", "Balance hídrico y comprobaciones", "Controles automáticos de coherencia; las advertencias se exportan sin recortar.", 3)
    w.table(["Control", "Resultado", "Observación"], [[c["control"], c["resultado"], c["observacion"]] for c in snapshot["validacion"]])
    w.section("Balance hídrico del evento")
    w.table(["Componente", "Racional (m³)", "SCS-CN (m³)"], [
        ["Precipitación", rb["precipitation_m3"], sb["precipitation_m3"]],
        ["Escorrentía (salida)", rb["outflow_m3"], sb["outflow_m3"]],
        ["Otras pérdidas", rb["other_losses_m3"], sb["other_losses_m3"]],
        ["Cambio de almacenamiento", rb["storage_change_m3"], sb["storage_change_m3"]],
        ["Residuo", rb["residual_m3"], sb["residual_m3"]],
    ], [None, NUM2, NUM2], autofilter=False)
    bal_head = w.row - 7
    w.section("Advertencias")
    w.table(["N.º", "Advertencia"], [[k + 1, t] for k, t in enumerate(snapshot.get("advertencias") or [])] or [[None, "Sin advertencias."]], autofilter=False)
    w.finish()
    chart = _chart_style(BarChart(), "Balance hídrico", "Componente", "Volumen (m³)", 16, 8)
    chart.add_data(Reference(w.ws, min_col=2, max_col=3, min_row=bal_head, max_row=bal_head + 3), titles_from_data=True)
    chart.set_categories(Reference(w.ws, min_col=1, min_row=bal_head + 1, max_row=bal_head + 3))
    w.ws.add_chart(chart, _anchor(w))

    # 13 Trazabilidad --------------------------------------------------------------------------
    w = sheet("13 Trazabilidad", "Metadatos y fuentes", "Identificación de la corrida, versión del programa, fuentes y archivos asociados.", 3)
    w.table(["Elemento", "Referencia / contenido", "Estado"], [
        ["Identificador del escenario", meta["id"], "Generado automáticamente"],
        ["Título", meta["titulo"], ""],
        ["Proyecto", meta["proyecto"], ""],
        ["Ubicación", meta["ubicacion"], ""],
        ["Fecha y zona horaria", meta["generado"], "ISO 8601"],
        ["Versión del programa", meta.get("version") or "—", ""],
        ["Commit", meta.get("commit") or "local (sin commit)", ""],
        ["Plataforma", meta.get("plataforma") or "—", ""],
        ["Repositorio", "https://github.com/jefersonrincon05-lab/hydropamplona-ai", ""],
        ["Estado de los datos", meta["estado_datos"], ""],
    ])
    w.section("Fuentes de datos y métodos")
    w.table(["Elemento", "Referencia"], [[s["elemento"], s["referencia"]] for s in snapshot["fuentes"]], autofilter=False)
    w.section("Archivos complementarios del paquete")
    w.table(["Archivo", "Contenido"], [[a, d] for a, d in (attachments or [])] or [["—", "Exportación individual sin paquete ZIP."]], autofilter=False)
    w.finish()

    # 14 Simulación 3D ------------------------------------------------------------------------
    w = sheet("14 Simulación 3D", "Simulación integrada de lluvia y escorrentía",
              "Exceso SCS-CN por celda y tránsito por depósitos lineales sobre la red D8 de la malla (zona 30 m o cabecera 8 m): el mismo cálculo del visor 3D.", 5)
    if simulation:
        s = simulation
        ev, summary, grid = s["evento"], s["resumen_evento"], s["malla"]
        w.keyvalue([
            ("Identificador del evento", "—", meta["id"], "—", "meta.id"),
            ("Precipitación del evento", "P", ev["precipitation_mm"], "mm", "simulation.precipitation_mm", NUM2),
            ("Duración", "D", ev["duration_min"], "min", "simulation.duration_min", NUM2),
            ("Intensidad", "i", s["intensidad_mm_h"], "mm/h", "P/D", NUM2),
            ("Humedad antecedente", "AMC", ev["moisture"], "—", "moisture"),
            ("Área simulada", "A", summary["area_km2"], "km²", "Celdas con CN de la cabecera", NUM4),
            ("CN medio ponderado", "CN", summary["mean_cn"], "—", "Coberturas IGAC/WorldCover, suelo C", NUM2),
            ("Superficie impermeable media", "fi", summary["impervious_pct"], "%", "Malla de simulación", NUM2),
            ("Coeficiente de escorrentía del evento", "Q/P", summary["runoff_coefficient"], "—", "Volumen SCS-CN / lluvia", NUM4),
            ("Volumen de lluvia", "Vp", summary["rain_volume_m3"], "m³", "P·A", NUM2),
            ("Volumen de escorrentía generado", "Vg", s["volumen_generado_m3"], "m³", "Tránsito", NUM2),
            ("Volumen salido por la salida o bordes", "Vs", s["volumen_salido_m3"], "m³", "Tránsito", NUM2),
            ("Volumen en tránsito al final", "Vt", s["volumen_en_transito_m3"], "m³", "Tránsito", NUM2),
            ("Error de balance", "—", s["error_balance_pct"], "%", "(Vg − Vs − Vt)/Vg", SCI),
            ("Caudal pico en la salida", "Qp", s["caudal_pico_salida_m3_s"], "m³/s", "Celda de mayor área contribuyente", NUM4),
            ("Tiempo al pico en la salida", "tp", s["tiempo_pico_salida_min"], "min", "Hidrograma de la salida", NUM2),
            ("Caudal pico máximo por celda", "q_máx", s["caudal_pico_max_celda_m3_s"], "m³/s", "Todas las celdas", NUM4),
            ("Malla", "—", f"{grid['rows']} × {grid['columns']} celdas de {grid['cell_m']:g} m", "—", "simulation.grid"),
            ("Celdas activas", "n", grid["celdas_activas"], "—", "CN > 0", INT),
            ("Sistema de coordenadas", "—", grid["crs"], "—", "manifest del gemelo 3D"),
            ("Paso de tiempo", "Δt", s["paso_s"], "s", "min(L/V), 0,5–5 s", NUM2),
            ("Duración simulada", "T", s["fin_min"], "min", "D + 75 min de vaciado", NUM2),
            ("Variable de color del visor", "—", s["escala"]["variable"], s["escala"]["unidad"], s["escala"]["normalizacion"]),
            ("Modo de la escala", "—", s["escala"]["modo"], "—", s["escala"]["criterio_maximo"]),
        ])
        if s.get("estado_visor"):
            w.section("Estado del visor al exportar")
            w.table(["Elemento", "Valor"], [[k, str(v)] for k, v in s["estado_visor"].items()], autofilter=False)
        w.section("Hidrograma en la salida de la malla")
        h_head, h_last = w.table(["Tiempo (min)", "Caudal (m³/s)", "Lluvia acumulada (mm)"],
                                 [[h["t_min"], h["q_m3_s"], h["lluvia_acum_mm"]] for h in s["hidrograma"]], [NUM2, NUM4, NUM2], autofilter=False)
        w.section("Método y supuestos")
        w.table(["N.º", "Supuesto"], [[0, s["metodo"]]] + [[k + 1, t] for k, t in enumerate(s["supuestos"])], autofilter=False)
        w.finish()
        chart = _chart_style(LineChart(), "Hidrograma de la simulación 3D", "Tiempo (min)", "Caudal (m³/s)", 18, 9)
        chart.add_data(Reference(w.ws, min_col=2, min_row=h_head, max_row=h_last), titles_from_data=True)
        chart.set_categories(Reference(w.ws, min_col=1, min_row=h_head + 1, max_row=h_last))
        w.ws.add_chart(chart, _anchor(w))
    else:
        w.not_executed(reason("simulacion"))
        w.finish()

    # 15 Intensidad espacial ------------------------------------------------------------------
    w = sheet("15 Intensidad espacial", "Distribución espacial de la escorrentía",
              "Caudal pico de tránsito por celda clasificado con la escala cromática del visor. No es profundidad ni mancha de inundación.", 9)
    if simulation:
        s = simulation
        head, last = w.table(["Clase", "Color", "Desde (m³/s)", "Hasta (m³/s)", "Celdas", "Área (km²)", "Porcentaje de celdas"],
                             [[d["clase"], d["color"], d["desde"], d["hasta"], d["celdas"], d["area_km2"], d["porcentaje"] / 100]
                              for d in s["distribucion"]], [None, None, SCI, SCI, INT, NUM4, PCT],
                             totals=["TOTAL", None, None, None, "=SUM(E6:E11)", "=SUM(F6:F11)", "=SUM(G6:G11)"])
        for k, d in enumerate(s["distribucion"]):
            cell = w.ws.cell(head + 1 + k, 2)
            cell.fill = PatternFill("solid", fgColor=d["color"].lstrip("#"))
            cell.font = Font(color=WHITE if k >= 3 else "1E2B30", size=10)
        w.note(f"Celdas con caudal pico por debajo del mínimo de la escala ({s['escala']['minimo']:g} m³/s): {s['celdas_bajo_minimo']}.")
        w.section(f"Celdas de mayor caudal pico (las {len(s['celdas_mayor_caudal'])} primeras)")
        w.table(["Celda", "Fila", "Columna", "x local (m)", "y local (m)", "Caudal pico (m³/s)", "Tiempo al pico (min)",
                 "Área contribuyente (km²)", "Clase"],
                [[c["celda"], c["fila"], c["columna"], c["x_local_m"], c["y_local_m"], c["caudal_pico_m3_s"], c["tiempo_pico_min"],
                  c["area_contribuyente_km2"], c["clase"]] for c in s["celdas_mayor_caudal"]],
                [INT, INT, INT, NUM2, NUM2, NUM4, NUM2, NUM4, None], autofilter=False)
        w.note("La distribución completa celda a celda está en los archivos complementarios intensidad-escorrentia.csv y "
               "caudal-pico.tif del paquete ZIP (mismo escenario).")
        w.finish()
        chart = _chart_style(BarChart(), "Celdas por clase de intensidad", "Clase", "Celdas", 15, 8)
        chart.add_data(Reference(w.ws, min_col=5, min_row=head, max_row=head + 6), titles_from_data=True)
        chart.set_categories(Reference(w.ws, min_col=1, min_row=head + 1, max_row=head + 6))
        w.ws.add_chart(chart, _anchor(w))
    else:
        w.not_executed(reason("intensidad"))
        w.finish()

    book.active = 0
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def _summary_chart(w: SheetWriter, rational: dict, scs: dict, P: float, area: float):
    """Gráfico de lámina y pérdidas por método con datos auxiliares al lado de la tabla de resumen."""
    ws = w.ws
    col = w.max_columns + 2
    start = 30
    ws.cell(start, col, "Método").font = META_FONT
    ws.cell(start, col + 1, "Lámina (mm)").font = META_FONT
    ws.cell(start, col + 2, "Pérdidas (mm)").font = META_FONT
    for k, (name, data) in enumerate((("Racional", rational), ("SCS-CN", scs)), 1):
        ws.cell(start + k, col, name)
        ws.cell(start + k, col + 1, data["runoff_mm"]).number_format = NUM2
        ws.cell(start + k, col + 2, data["losses_mm"]).number_format = NUM2
    chart = _chart_style(BarChart(), "Lámina escurrida y pérdidas por método", "Método", "mm", 15, 8)
    chart.type = "col"
    chart.grouping = "stacked"
    chart.overlap = 100
    chart.add_data(Reference(ws, min_col=col + 1, max_col=col + 2, min_row=start, max_row=start + 2), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=col, min_row=start + 1, max_row=start + 2))
    ws.add_chart(chart, f"{get_column_letter(col)}5")
