from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, List, Optional

import pandas as pd


AVE_BLUE = "#0F1C75"
AVE_LIGHT_BLUE = "#1C73F5"
AVE_GREEN = "#00AB0D"
AVE_YELLOW = "#FFB500"
AVE_RED = "#D62828"
AVE_LIGHT = "#F4F8FF"
AVE_GRAY = "#E7EAF0"


def _safe_df(df: Optional[pd.DataFrame]) -> pd.DataFrame:
    return df.copy() if isinstance(df, pd.DataFrame) else pd.DataFrame()


def _pending_students(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()
    mask = pd.Series(False, index=df.index)
    if "nunca_ingreso" in df.columns:
        mask |= df["nunca_ingreso"].fillna(False).astype(bool)
    if "ingreso_no_inicio" in df.columns:
        mask |= df["ingreso_no_inicio"].fillna(False).astype(bool)
    if "actividades_pendientes" in df.columns:
        mask |= pd.to_numeric(df["actividades_pendientes"], errors="coerce").fillna(0) > 0
    if "brecha_pct" in df.columns:
        mask |= pd.to_numeric(df["brecha_pct"], errors="coerce").fillna(0) >= 15
    if "nivel_riesgo" in df.columns:
        mask |= df["nivel_riesgo"].astype(str).isin(["Alto", "Medio"])
    return df.loc[mask].copy()


def _write_title(ws, workbook, title: str, subtitle: str, last_col: int = 7) -> int:
    title_fmt = workbook.add_format({
        "bold": True, "font_size": 18, "font_color": "#FFFFFF",
        "bg_color": AVE_BLUE, "align": "left", "valign": "vcenter",
    })
    subtitle_fmt = workbook.add_format({
        "font_size": 10, "font_color": "#FFFFFF", "bg_color": AVE_LIGHT_BLUE,
        "align": "left", "valign": "vcenter",
    })
    ws.merge_range(0, 0, 0, last_col, title, title_fmt)
    ws.merge_range(1, 0, 1, last_col, subtitle, subtitle_fmt)
    ws.set_row(0, 28)
    ws.set_row(1, 20)
    return 3


def _write_dataframe(ws, workbook, df: pd.DataFrame, start_row: int, start_col: int = 0, table_name: str = "DataTable") -> int:
    if df.empty:
        empty_fmt = workbook.add_format({"italic": True, "font_color": "#666666"})
        ws.write(start_row, start_col, "Sin datos disponibles", empty_fmt)
        return start_row + 2

    clean = df.copy()
    for col in clean.columns:
        if pd.api.types.is_datetime64_any_dtype(clean[col]):
            clean[col] = clean[col].dt.strftime("%Y-%m-%d %H:%M")
        else:
            clean[col] = clean[col].map(lambda x: x.isoformat() if hasattr(x, "isoformat") else x)
    clean = clean.where(pd.notna(clean), "")

    columns = [{"header": str(c)} for c in clean.columns]
    rows = clean.values.tolist()
    end_row = start_row + len(rows)
    end_col = start_col + len(columns) - 1
    ws.add_table(start_row, start_col, end_row, end_col, {
        "name": table_name,
        "columns": columns,
        "data": rows,
        "style": "Table Style Medium 2",
    })
    ws.freeze_panes(start_row + 1, 0)

    for idx, col in enumerate(clean.columns):
        values = clean[col].astype(str).replace("nan", "")
        max_len = max([len(str(col))] + [len(v) for v in values.head(300)])
        width = min(max(max_len + 2, 11), 38)
        ws.set_column(start_col + idx, start_col + idx, width)
    return end_row + 2


def _write_metadata(ws, workbook, metadata: List[tuple[str, Any]], start_row: int) -> int:
    label_fmt = workbook.add_format({"bold": True, "font_color": AVE_BLUE, "bg_color": AVE_LIGHT, "border": 1})
    value_fmt = workbook.add_format({"border": 1, "text_wrap": True})
    row = start_row
    for label, value in metadata:
        ws.write(row, 0, label, label_fmt)
        ws.merge_range(row, 1, row, 5, "" if value is None else str(value), value_fmt)
        row += 1
    ws.set_column(0, 0, 25)
    ws.set_column(1, 5, 18)
    return row + 1


def _write_summary_sheet(
    workbook,
    summary: Dict[str, Any],
    course_name: str,
    report_name: str,
    fecha_inicio_analisis: str,
    fecha_fin_analisis: str,
    fecha_corte: str,
    usuario_generador: str,
    aulas_canvas: List[Dict[str, Any]],
    previous_report: Optional[Dict[str, Any]] = None,
):
    ws = workbook.add_worksheet("Resumen ejecutivo")
    row = _write_title(ws, workbook, "Plataforma Académica AVE UVG", report_name, 7)
    row = _write_metadata(ws, workbook, [
        ("Curso / periodo", course_name),
        ("Rango de análisis", f"{fecha_inicio_analisis} al {fecha_fin_analisis}"),
        ("Fecha de corte", fecha_corte),
        ("Responsable", usuario_generador),
        ("Aulas o secciones", len(aulas_canvas or [])),
    ], row)

    section_fmt = workbook.add_format({"bold": True, "font_size": 13, "font_color": "#FFFFFF", "bg_color": AVE_BLUE})
    metric_label = workbook.add_format({"bold": True, "font_color": AVE_BLUE, "bg_color": AVE_LIGHT, "border": 1, "align": "center"})
    metric_value = workbook.add_format({"bold": True, "font_size": 16, "font_color": AVE_BLUE, "border": 1, "align": "center", "num_format": "0.0"})
    integer_value = workbook.add_format({"bold": True, "font_size": 16, "font_color": AVE_BLUE, "border": 1, "align": "center", "num_format": "0"})

    ws.merge_range(row, 0, row, 7, "Indicadores principales", section_fmt)
    row += 1
    metrics = [
        ("Total estudiantes", summary.get("total_estudiantes", 0), False),
        ("Avance real (%)", summary.get("avance_real_promedio", 0), True),
        ("Avance esperado (%)", summary.get("avance_esperado_promedio", 0), True),
        ("Brecha promedio (%)", summary.get("brecha_promedio", 0), True),
        ("Riesgo bajo", summary.get("riesgo_bajo", 0), False),
        ("Riesgo medio", summary.get("riesgo_medio", 0), False),
        ("Riesgo alto", summary.get("riesgo_alto", 0), False),
        ("Nunca ingresó", summary.get("nunca_ingreso", 0), False),
    ]
    for i, (label, value, decimal) in enumerate(metrics):
        col = i
        ws.write(row, col, label, metric_label)
        ws.write(row + 1, col, value or 0, metric_value if decimal else integer_value)
    ws.set_row(row, 34)
    ws.set_row(row + 1, 32)
    ws.set_column(0, 7, 18)
    row += 4

    risk_data = pd.DataFrame({
        "Nivel": ["Bajo", "Medio", "Alto"],
        "Cantidad": [summary.get("riesgo_bajo", 0), summary.get("riesgo_medio", 0), summary.get("riesgo_alto", 0)],
    })
    ws.write(row, 0, "Distribución de riesgo", section_fmt)
    ws.write_row(row + 1, 0, risk_data.columns.tolist(), metric_label)
    for r_idx, values in enumerate(risk_data.values.tolist(), row + 2):
        ws.write_row(r_idx, 0, values)
    chart = workbook.add_chart({"type": "column"})
    chart.add_series({
        "name": "Estudiantes",
        "categories": ["Resumen ejecutivo", row + 2, 0, row + 4, 0],
        "values": ["Resumen ejecutivo", row + 2, 1, row + 4, 1],
        "fill": {"color": AVE_LIGHT_BLUE},
        "data_labels": {"value": True},
    })
    chart.set_title({"name": "Estudiantes por nivel de riesgo"})
    chart.set_legend({"none": True})
    chart.set_style(10)
    ws.insert_chart(row, 3, chart, {"x_scale": 1.35, "y_scale": 1.15})

    if previous_report and previous_report.get("resumen"):
        prev = previous_report["resumen"]
        trend_row = row + 18
        ws.merge_range(trend_row, 0, trend_row, 7, "Comparación con el corte anterior", section_fmt)
        trend = pd.DataFrame([
            ["Avance real promedio", prev.get("avance_real_promedio", 0), summary.get("avance_real_promedio", 0)],
            ["Brecha promedio", prev.get("brecha_promedio", 0), summary.get("brecha_promedio", 0)],
            ["Riesgo alto", prev.get("riesgo_alto", 0), summary.get("riesgo_alto", 0)],
            ["Nunca ingresó", prev.get("nunca_ingreso", 0), summary.get("nunca_ingreso", 0)],
        ], columns=["Indicador", "Anterior", "Actual"])
        _write_dataframe(ws, workbook, trend, trend_row + 1, 0, "TrendTable")


def generate_executive_excel(
    df: pd.DataFrame,
    summary: Dict[str, Any],
    course_name: str,
    report_name: str,
    fecha_inicio_analisis: str,
    fecha_fin_analisis: str,
    fecha_corte: str,
    usuario_generador: str,
    aulas_canvas: Optional[List[Dict[str, Any]]] = None,
    previous_report: Optional[Dict[str, Any]] = None,
) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        workbook = writer.book
        workbook.set_properties({"title": report_name, "author": usuario_generador, "company": "AVE UVG"})
        _write_summary_sheet(
            workbook, summary, course_name, report_name, fecha_inicio_analisis,
            fecha_fin_analisis, fecha_corte, usuario_generador, aulas_canvas or [], previous_report,
        )

        students = _safe_df(df)
        ws_students = workbook.add_worksheet("Detalle estudiantes")
        _write_title(ws_students, workbook, "Detalle académico por estudiante", course_name, max(len(students.columns) - 1, 7))
        _write_dataframe(ws_students, workbook, students, 3, 0, "StudentsTable")
        if "nivel_riesgo" in students.columns and len(students):
            risk_col = students.columns.get_loc("nivel_riesgo")
            first = 4
            last = 3 + len(students)
            ws_students.conditional_format(first, risk_col, last, risk_col, {"type": "text", "criteria": "containing", "value": "Alto", "format": workbook.add_format({"bg_color": "#F4CCCC", "font_color": "#9C0006"})})
            ws_students.conditional_format(first, risk_col, last, risk_col, {"type": "text", "criteria": "containing", "value": "Medio", "format": workbook.add_format({"bg_color": "#FFF2CC", "font_color": "#7F6000"})})
            ws_students.conditional_format(first, risk_col, last, risk_col, {"type": "text", "criteria": "containing", "value": "Bajo", "format": workbook.add_format({"bg_color": "#D9EAD3", "font_color": "#274E13"})})

        pending = _pending_students(students)
        ws_pending = workbook.add_worksheet("Estudiantes pendientes")
        _write_title(ws_pending, workbook, "Estudiantes pendientes y con alertas", course_name, max(len(pending.columns) - 1, 7))
        _write_dataframe(ws_pending, workbook, pending, 3, 0, "PendingTable")

        aulas_df = pd.DataFrame(aulas_canvas or [])
        ws_aulas = workbook.add_worksheet("Aulas Canvas")
        _write_title(ws_aulas, workbook, "Aulas y secciones incluidas", course_name, max(len(aulas_df.columns) - 1, 7))
        _write_dataframe(ws_aulas, workbook, aulas_df, 3, 0, "ClassroomsTable")

    output.seek(0)
    return output.getvalue()


def generate_pending_students_excel(
    df: pd.DataFrame,
    summary: Dict[str, Any],
    course_name: str,
    report_name: str,
    fecha_inicio_analisis: str,
    fecha_fin_analisis: str,
    fecha_corte: str,
    usuario_generador: str,
    aulas_canvas: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    output = BytesIO()
    pending = _pending_students(_safe_df(df))
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        workbook = writer.book
        workbook.set_properties({"title": report_name, "author": usuario_generador, "company": "AVE UVG"})
        _write_summary_sheet(
            workbook, summary, course_name, report_name, fecha_inicio_analisis,
            fecha_fin_analisis, fecha_corte, usuario_generador, aulas_canvas or [], None,
        )
        ws = workbook.add_worksheet("Pendientes")
        _write_title(ws, workbook, "Reporte operativo de estudiantes pendientes", course_name, max(len(pending.columns) - 1, 7))
        _write_dataframe(ws, workbook, pending, 3, 0, "OperationalPendingTable")
        aulas_df = pd.DataFrame(aulas_canvas or [])
        ws_aulas = workbook.add_worksheet("Aulas Canvas")
        _write_title(ws_aulas, workbook, "Aulas y secciones incluidas", course_name, max(len(aulas_df.columns) - 1, 7))
        _write_dataframe(ws_aulas, workbook, aulas_df, 3, 0, "PendingClassroomsTable")
    output.seek(0)
    return output.getvalue()
