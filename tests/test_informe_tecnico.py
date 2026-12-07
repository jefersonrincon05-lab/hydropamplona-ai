"""El informe técnico recalcula en el servidor y presenta una memoria de cálculo estructurada."""
import io
import shutil
import subprocess

import openpyxl
import pytest
from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)

HYDROLOGY = dict(precipitation_mm=28, intensity_mm_h=28, duration_minutes=60, concentration_minutes=30,
                 area_km2=0.5, runoff_coefficient=0.45, curve_number=75, moisture="normal",
                 initial_abstraction_ratio=0.2, impervious_pct=30, vegetation_pct=40)
ROWS = [dict(escenario="Actual", lluvia_mm=28, pico_m3_s=1.886, volumen_m3=6790)]


def report(**extra):
    payload = dict(title="Prueba", rows=ROWS, hydrology=HYDROLOGY, method="rational", dataset="Escenarios")
    payload.update(extra)
    return client.post("/api/export/pdf", json=payload)


def test_pdf_estructurado_se_genera():
    response = report()
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert response.content.count(b"/Type /Page\n") + response.content.count(b"/Type /Page ") >= 3


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext no está instalado")
def test_pdf_contiene_las_secciones_y_el_valor_recalculado(tmp_path):
    path = tmp_path / "informe.pdf"
    path.write_bytes(report().content)
    text = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout
    for heading in ("1. Resumen de resultados", "2. Objeto y alcance", "3. Datos de entrada", "4. Metodología y ecuaciones",
                    "5. Resultados", "5.3 Hidrograma de crecida", "6. Verificación de validez", "7. Supuestos y limitaciones", "8. Referencias", "Anexo A"):
        assert heading in text, heading
    # C_eq = 0,3·0,9 + 0,4·0,2 + 0,3·0,45 = 0,485; Qp = 0,485·28·0,5/3,6 = 1,886 m³/s
    assert "0,485" in text and "1,886" in text


def test_pdf_sin_tabla_pero_con_hidrologia():
    assert report(rows=[]).status_code == 200


def test_pdf_rechaza_entradas_invalidas():
    assert report(hydrology={**HYDROLOGY, "precipitation_mm": -1}).status_code == 422


def test_excel_incluye_parametros_y_resultados():
    response = client.post("/api/export/xlsx", json=dict(rows=ROWS, hydrology=HYDROLOGY, method="scs_cn"))
    assert response.status_code == 200
    book = openpyxl.load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["Parámetros", "Resultados", "Hidrograma", "Tabla"]
    values = {row[0]: row[2:] for row in book["Resultados"].iter_rows(values_only=True)}
    assert values["Caudal pico"][0] == pytest.approx(0.485 * 28 * 0.5 / 3.6)


def test_exportacion_sin_hidrologia_sigue_funcionando():
    for file_format in ("csv", "xlsx", "pdf"):
        assert client.post(f"/api/export/{file_format}", json=dict(rows=ROWS)).status_code == 200


def test_informe_con_tormenta_idf_incluye_el_hidrograma():
    design = dict(mode="idf", peak_position=0.5, return_period_years=25,
                  idf=dict(k=1000, m=0.2, c=10, n=0.75, return_period_years=25))
    response = client.post("/api/export/xlsx", json=dict(rows=ROWS, hydrology=HYDROLOGY, method="scs_cn", design=design))
    book = openpyxl.load_workbook(io.BytesIO(response.content))
    flows = [row[3] for row in book["Hidrograma"].iter_rows(min_row=2, values_only=True)]
    assert max(flows) > 0 and flows[0] == 0
    assert report(design=design).status_code == 200


def test_informe_ignora_una_tormenta_invalida():
    assert report(design=dict(mode="idf", idf=dict(k=-1, m=0, c=0, n=1, return_period_years=2))).status_code == 200
