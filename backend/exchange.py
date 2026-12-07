"""Read station spreadsheets and render portable result tables."""
import csv
import io
import math
import zipfile
from datetime import date, datetime
from pathlib import Path
from xml.etree.ElementTree import ParseError

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

MAX_ROWS = 20_000
ALIASES = {
    "id": ("id", "station_id", "estacion", "estación", "codigo", "código"),
    "longitude": ("longitude", "lon", "longitud"),
    "latitude": ("latitude", "lat", "latitud"),
    "precipitation_mm": ("precipitation_mm", "precipitacion_mm", "precipitación_mm", "lluvia_mm"),
    "timestamp": ("timestamp", "fecha", "fecha_hora"),
}


def import_stations(filename: str, data: bytes) -> dict:
    """Read a common interval from station records, preserving historic observations."""
    suffix = Path(filename).suffix.casefold()
    try:
        if suffix == ".csv":
            content = data.decode("utf-8-sig")
            dialect = csv.Sniffer().sniff(content[:4096], delimiters=",;\t")
            return _read_rows(csv.reader(io.StringIO(content), dialect))
        if suffix == ".xlsx":
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 64 * 1024**2:
                    raise ValueError("El tamaño descomprimido de Excel excede 64 MiB.")
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
            try:
                return _read_rows(workbook.active.iter_rows(values_only=True))
            finally:
                workbook.close()
    except (csv.Error, UnicodeError, zipfile.BadZipFile, InvalidFileException, ParseError, KeyError, OSError) as exc:
        raise ValueError("Archivo inválido. Usa CSV UTF-8 o Excel XLSX.") from exc
    raise ValueError("Formato de estaciones admitido: CSV UTF-8 o Excel XLSX.")


def _read_rows(rows) -> dict:
    header = next(rows, None)
    if not header:
        raise ValueError("El archivo no tiene encabezados.")
    labels = [str(value).strip().casefold() for value in header]
    fields = {
        key: next((labels.index(alias) for alias in aliases if alias in labels), None)
        for key, aliases in ALIASES.items()
    }
    if any(fields[key] is None for key in ("id", "longitude", "latitude", "precipitation_mm")):
        raise ValueError("Se necesitan las columnas id, longitud, latitud y precipitacion_mm.")

    records = []
    seen = set()
    locations = {}
    for line, row in enumerate(rows, start=2):
        if line > MAX_ROWS + 1:
            raise ValueError(f"El límite es de {MAX_ROWS} filas.")
        if not any(value is not None and value != "" for value in row):
            continue

        def value(key):
            index = fields[key]
            return row[index] if index is not None and index < len(row) else None

        try:
            station_id = str(value("id") or "").strip()
            lon, lat, depth = (
                float(str(value(key)).replace(",", "."))
                for key in ("longitude", "latitude", "precipitation_mm")
            )
            if not station_id or len(station_id) > 128 or not all(map(math.isfinite, (lon, lat, depth))):
                raise ValueError()
            if not -180 <= lon <= 180 or not -90 <= lat <= 90 or depth < 0:
                raise ValueError()
            stamp = value("timestamp")
            if fields["timestamp"] is not None:
                stamp = stamp.isoformat() if isinstance(stamp, (date, datetime)) else str(stamp or "").strip()
                parsed = datetime.fromisoformat(stamp)
                if parsed.tzinfo:
                    raise ValueError("Usa hora local sin sufijo de zona horaria.")
                stamp = parsed.isoformat()
            if (station_id, stamp) in seen:
                raise ValueError("Estación y fecha duplicadas.")
            if locations.setdefault(station_id, (lon, lat)) != (lon, lat):
                raise ValueError("La ubicación de una estación cambió entre registros.")
            seen.add((station_id, stamp))
        except (TypeError, ValueError, OverflowError) as exc:
            message = str(exc)
            raise ValueError(f"Fila {line} inválida. {message}".strip()) from exc
        records.append(dict(id=station_id, longitude=lon, latitude=lat, precipitation_mm=depth, timestamp=stamp))

    if not records:
        raise ValueError("Incluye al menos una observación.")
    latest = max(record["timestamp"] for record in records) if fields["timestamp"] is not None else None
    return {
        "stations": [{key: value for key, value in record.items() if key != "timestamp"}
                     for record in records if record["timestamp"] == latest],
        "records": records,
        "timestamp": latest,
    }


def _hydrology_sheets(book, inputs: dict, result: dict, method: str, flood: dict | None = None):
    """Hojas «Parámetros» y «Resultados» con las entradas y la comparación de métodos."""
    sheet = book.create_sheet("Parámetros", 0)
    sheet.append(["Parámetro", "Símbolo", "Valor", "Unidad"])
    for row in (
        ("Área de drenaje", "A", inputs["area_km2"], "km²"),
        ("Precipitación acumulada", "P", inputs["precipitation_mm"], "mm"),
        ("Intensidad de diseño", "i", inputs["intensity_mm_h"], "mm/h"),
        ("Duración de la lluvia", "D", inputs.get("duration_minutes"), "min"),
        ("Tiempo de concentración", "Tc", inputs.get("concentration_minutes"), "min"),
        ("Coeficiente de escorrentía (resto)", "C", inputs["runoff_coefficient"], "-"),
        ("Número de curva (resto)", "CN", inputs["curve_number"], "-"),
        ("Superficie impermeable", "-", inputs.get("impervious_pct", 0), "%"),
        ("Cobertura vegetal", "-", inputs.get("vegetation_pct", 0), "%"),
        ("Humedad antecedente", "AMC", inputs.get("moisture", "normal"), "-"),
        ("Relación de abstracción inicial", "Ia/S", inputs.get("initial_abstraction_ratio"), "-"),
        ("C equivalente", "C_eq", (result.get("composition") or {}).get("effective_coefficient"), "-"),
        ("CN equivalente", "CN_eq", (result.get("composition") or {}).get("effective_curve_number"), "-"),
        ("Método activo", "-", "Racional" if method == "rational" else "SCS-CN", "-"),
    ):
        sheet.append(list(row))
    results = book.create_sheet("Resultados", 1)
    results.append(["Magnitud", "Unidad", "Racional", "SCS-CN"])
    rational, scs = result["rational"], result["scs_cn"]
    rain = inputs["precipitation_mm"]
    for label, unit, key in (("Lámina escurrida", "mm", "runoff_mm"), ("Pérdidas", "mm", "losses_mm"),
                             ("Caudal pico", "m³/s", "peak_m3_s"), ("Volumen de escorrentía", "m³", "volume_m3")):
        results.append([label, unit, rational.get(key), scs.get(key)])
    results.append(["Coeficiente equivalente Q/P", "-", rational["runoff_mm"] / rain if rain else 0,
                    scs["runoff_mm"] / rain if rain else 0])
    results.append(["Tiempo al pico tp (NRCS)", "h", None, scs.get("unit_hydrograph_peak_time_h")])
    results.append(["Residuo del balance", "m³", rational["water_balance"]["residual_m3"], scs["water_balance"]["residual_m3"]])
    sheets = [sheet, results]
    if flood:
        series = book.create_sheet("Hidrograma", 2)
        series.append(["t (min)", "Lluvia del intervalo (mm)", "Exceso SCS-CN (mm)", "Q (m³/s)"])
        f = flood["flood"]
        for index, (t, q) in enumerate(zip(f["times_min"], f["flow_m3_s"])):
            interval = index - 1
            series.append([t, f["rain_mm"][interval] if 0 <= interval < len(f["rain_mm"]) else None,
                           f["excess_mm"][interval] if 0 <= interval < len(f["excess_mm"]) else None, q])
        results.append(["Caudal pico por convolución (HU NRCS)", "m³/s", None, f["peak_m3_s"]])
        results.append(["Tiempo al pico del hidrograma", "min", None, f["time_to_peak_min"]])
        results.append(["Pico racional con Cf", "m³/s", flood["rational"]["peak_m3_s"], None])
        sheets.append(series)
    for ws in sheets:
        ws.freeze_panes = "A2"
        ws.column_dimensions["A"].width = 38
        for column in "BCD":
            ws.column_dimensions[column].width = 16


def table_file(file_format: str, title: str, rows: list[dict], hydrology: tuple | None = None) -> tuple[bytes, str]:
    """Return a CSV, Excel or paginated PDF technical table."""
    columns = list(dict.fromkeys(field for row in rows for field in row))
    if len(columns) > 40:
        raise ValueError("La tabla admite hasta 40 columnas.")
    output = io.BytesIO()

    def safe_cell(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    if file_format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow([safe_cell(column) for column in columns])
        writer.writerows([safe_cell(row.get(column, "")) for column in columns] for row in rows)
        return buffer.getvalue().encode("utf-8-sig"), "text/csv"
    if file_format == "xlsx":
        book = Workbook()
        sheet = book.active
        sheet.title = "Tabla" if hydrology is not None else "Resultados"
        sheet.append([safe_cell(column) for column in columns])
        for row in rows:
            sheet.append([safe_cell(row.get(column, "")) for column in columns])
        sheet.freeze_panes = "A2"
        if hydrology is not None:
            _hydrology_sheets(book, *hydrology)
            if not rows:
                book.remove(sheet)
        book.save(output)
        return output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    styles = getSampleStyleSheet()
    elements = [
        Paragraph(escape(title[:250]), styles["Title"]),
        Paragraph("HydroPamplona AI · Memoria de cálculo", styles["Heading2"]),
        Paragraph("Resultados del escenario suministrado. Las estimaciones requieren "
                  "evaluación local antes de aplicarse a un diseño.", styles["BodyText"]),
        Spacer(1, 12),
    ]
    if columns and rows:
        for index in range(0, len(columns), 8):
            group = columns[index:index + 8]
            width = 735 / len(group)
            cells = [[Paragraph(escape(str(column)[:200]), styles["BodyText"]) for column in group]]
            cells.extend([
                Paragraph(escape(str(row.get(column, ""))[:300]), styles["BodyText"])
                for column in group
            ] for row in rows)
            table = Table(cells, colWidths=[width] * len(group), repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#cbe9ef")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#edf3f7")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            elements.extend((table, Spacer(1, 12)))
    SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=48, rightMargin=48).build(elements)
    return output.getvalue(), "application/pdf"
