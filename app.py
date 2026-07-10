from __future__ import annotations

from datetime import date, timedelta
import pandas as pd
import streamlit as st

from modules.canvas_client import (
    CANVAS_BASE_URL,
    test_canvas_connection,
    get_canvas_courses,
    get_course_sections,
    collect_course_dataset,
    run_canvas_diagnostics,
)
from modules.supabase_client import (
    test_supabase_connection,
    save_report_snapshot,
    get_previous_report,
    list_program_courses,
    sync_program_courses,
    upsert_canvas_classrooms,
)
from modules.course_catalog import (
    DEFAULT_COURSE_CATALOG,
    match_courses_by_patterns,
    parse_section_from_canvas_name,
    infer_period_from_canvas_name,
)
from modules.academic_metrics import (
    consolidate_datasets,
    add_expected_gap_and_risk,
    build_summary,
    risk_ranking,
    section_comparison,
)
from modules.ui_styles import apply_ave_styles, metric_card
from modules.report_pdf import generate_executive_pdf, generate_pending_students_pdf
from modules.report_excel import generate_executive_excel, generate_pending_students_excel

st.set_page_config(page_title="Plataforma Académica AVE - Fase 5", page_icon="📊", layout="wide")
apply_ave_styles()

# -------------------------------------------------------------------
# Estado de sesión
# -------------------------------------------------------------------
st.session_state.setdefault("canvas_token", "")
st.session_state.setdefault("courses", [])
st.session_state.setdefault("program_courses", DEFAULT_COURSE_CATALOG.copy())
st.session_state.setdefault("selected_program_course", None)
st.session_state.setdefault("selected_program_course_id", None)
st.session_state.setdefault("selected_course_ids", [])
st.session_state.setdefault("selected_course_labels", [])
st.session_state.setdefault("selected_aulas_metadata", [])
st.session_state.setdefault("datasets", [])
st.session_state.setdefault("student_metrics_df", pd.DataFrame())
st.session_state.setdefault("summary", {})
st.session_state.setdefault("course_consolidated_name", "")
st.session_state.setdefault("selected_periodo", "2026-1")
st.session_state.setdefault("last_saved_report_id", None)

# -------------------------------------------------------------------
# Encabezado
# -------------------------------------------------------------------
col_logo, col_title = st.columns([1, 5])
with col_logo:
    st.image("assets/logo_ave.jpg", width=150)
with col_title:
    st.markdown(
        """
        <div class="ave-title">Plataforma Académica AVE UVG</div>
        <div class="ave-subtitle">
        Fase 5: gestión centralizada por curso académico, secciones Canvas, periodo y corte histórico.
        </div>
        """,
        unsafe_allow_html=True,
    )
st.divider()

# -------------------------------------------------------------------
# Sidebar
# -------------------------------------------------------------------
st.sidebar.title("AVE UVG")
st.sidebar.caption("Análisis académico integrado")
if st.session_state.get("canvas_token"):
    st.sidebar.success("Token Canvas cargado en esta sesión")
else:
    st.sidebar.warning("Token Canvas pendiente")

curso_sidebar = st.session_state.get("selected_program_course") or {}
if curso_sidebar:
    st.sidebar.info(f"Curso activo: {curso_sidebar.get('nombre_curso')}\n\nPeriodo: {st.session_state.get('selected_periodo')}")

menu = st.sidebar.radio(
    "Menú principal",
    [
        "1. Configuración",
        "2. Catálogo de cursos",
        "3. Selección automática de secciones",
        "4. Diagnóstico Canvas",
        "5. Carga académica",
        "6. Análisis Fase 5",
        "7. Guardar corte histórico",
        "8. Dashboard ejecutivo",
        "9. Reporte ejecutivo PDF y Excel",
        "10. Reporte de estudiantes pendientes PDF y Excel",
        "11. Resumen de Fase 5",
    ],
)

# -------------------------------------------------------------------
# 1. Configuración
# -------------------------------------------------------------------
if menu == "1. Configuración":
    st.header("1. Configuración de conexiones")
    st.write("Cada asesor puede ingresar su token personal de Canvas directamente desde la aplicación.")
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Canvas LMS")
        st.code(CANVAS_BASE_URL, language="text")
        token_input = st.text_input(
            "Ingrese token personal de Canvas",
            value=st.session_state.get("canvas_token", ""),
            type="password",
            help="El token se guarda únicamente durante la sesión activa de Streamlit.",
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Guardar token en sesión"):
                st.session_state["canvas_token"] = token_input.strip()
                st.success("Token guardado en esta sesión.")
        with c2:
            if st.button("Limpiar token"):
                st.session_state["canvas_token"] = ""
                st.warning("Token eliminado de la sesión.")
        if st.button("Probar conexión con Canvas"):
            ok, result = test_canvas_connection(token_input.strip() or None)
            if ok:
                st.success("Conexión con Canvas exitosa.")
                st.json(result)
            else:
                st.error("No se pudo conectar con Canvas.")
                st.write(result)
    with col2:
        st.subheader("Supabase")
        st.write("Para esta fase se recomienda crear una base nueva y ejecutar `database/schema_fase5.sql`.")
        if st.button("Probar conexión con Supabase"):
            ok, result = test_supabase_connection()
            if ok:
                st.success(result)
            else:
                st.error("No se pudo conectar con Supabase.")
                st.write(result)
        st.warning("Usa la `service_role key` en Secrets de Streamlit para guardar cortes con RLS activo.")

# -------------------------------------------------------------------
# 2. Catálogo de cursos
# -------------------------------------------------------------------
elif menu == "2. Catálogo de cursos":
    st.header("2. Catálogo centralizado de cursos académicos")
    st.markdown(
        """
        Esta fase usa una sola base centralizada, pero separa todo por **curso académico**, **periodo**,
        **aula/sección Canvas** y **corte histórico**. Así se evita sobrescribir estudiantes aunque una persona
        esté inscrita en varios cursos.
        """
    )

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Cargar catálogo desde Supabase"):
            ok, rows = list_program_courses()
            if ok and rows:
                st.session_state["program_courses"] = rows
                st.success(f"Se cargaron {len(rows)} cursos desde Supabase.")
            elif ok:
                st.warning("La tabla existe, pero no tiene cursos. Puedes sincronizar los cursos base.")
            else:
                st.error("No se pudo cargar el catálogo. Verifica que ejecutaste schema_fase5.sql.")
                st.write(rows)
    with col_b:
        if st.button("Sincronizar cursos base con Supabase"):
            ok, result = sync_program_courses(DEFAULT_COURSE_CATALOG)
            if ok:
                st.success("Cursos base sincronizados correctamente.")
                ok2, rows = list_program_courses()
                if ok2 and rows:
                    st.session_state["program_courses"] = rows
            else:
                st.error("No se pudo sincronizar el catálogo.")
                st.write(result)

    catalog_df = pd.DataFrame(st.session_state.get("program_courses", DEFAULT_COURSE_CATALOG))
    st.subheader("Cursos académicos registrados")
    st.dataframe(catalog_df, use_container_width=True)

    st.subheader("Agregar o actualizar curso")
    with st.form("form_course_catalog"):
        c1, c2 = st.columns(2)
        with c1:
            nombre_curso = st.text_input("Nombre del curso", value="")
            nombre_corto = st.text_input("Nombre corto", value="")
        with c2:
            patrones = st.text_input("Patrones de búsqueda en Canvas", value="")
            periodo = st.text_input("Periodo default", value="2026-1")
        estado = st.selectbox("Estado", ["Activo", "Inactivo"], index=0)
        submitted = st.form_submit_button("Guardar curso en Supabase")
        if submitted:
            if not nombre_curso or not nombre_corto or not patrones:
                st.error("Completa nombre del curso, nombre corto y patrones de búsqueda.")
            else:
                ok, result = sync_program_courses([{
                    "nombre_curso": nombre_curso,
                    "nombre_corto": nombre_corto,
                    "patrones_busqueda": patrones,
                    "periodo_default": periodo,
                    "estado": estado,
                }])
                if ok:
                    st.success("Curso guardado/actualizado en Supabase.")
                else:
                    st.error("No se pudo guardar el curso.")
                    st.write(result)

# -------------------------------------------------------------------
# 3. Selección automática de secciones
# -------------------------------------------------------------------
elif menu == "3. Selección automática de secciones":
    st.header("3. Selección de cualquier curso o conjunto de secciones Canvas")
    st.write(
        "Puedes trabajar con un curso del catálogo de Supabase o seleccionar directamente cualquier curso disponible en Canvas. "
        "La selección directa no modifica la estructura de tu base de datos."
    )

    selection_mode = st.radio(
        "Modo de selección",
        ["Curso registrado en el catálogo", "Cualquier curso de Canvas"],
        horizontal=True,
    )

    if st.button("Cargar/actualizar cursos desde Canvas"):
        ok, courses = get_canvas_courses()
        if ok:
            st.session_state["courses"] = courses
            st.success(f"Se cargaron {len(courses)} cursos desde Canvas.")
        else:
            st.error("No se pudieron cargar los cursos desde Canvas.")
            st.write(courses)

    courses = st.session_state.get("courses", [])

    if selection_mode == "Curso registrado en el catálogo":
        catalog = [c for c in st.session_state.get("program_courses", DEFAULT_COURSE_CATALOG) if c.get("estado", "Activo") == "Activo"]
        if not catalog:
            st.warning("No hay cursos activos en el catálogo. Usa la opción 'Cualquier curso de Canvas'.")
            st.stop()

        course_options = {f'{c.get("nombre_curso")} ({c.get("nombre_corto")})': c for c in catalog}
        selected_label = st.selectbox("Seleccione el curso académico a analizar", options=list(course_options.keys()))
        selected_program = course_options[selected_label]
        st.session_state["selected_program_course"] = selected_program
        st.session_state["selected_program_course_id"] = selected_program.get("id")
        st.session_state["course_consolidated_name"] = selected_program.get("nombre_curso")

        periodo = st.text_input("Periodo/cohorte del análisis", value=selected_program.get("periodo_default") or st.session_state.get("selected_periodo", "2026-1"))
        st.session_state["selected_periodo"] = periodo.strip() or "Sin periodo"
        st.info(f"Patrones de búsqueda: {selected_program.get('patrones_busqueda')}")

        if courses:
            matches = match_courses_by_patterns(courses, selected_program.get("patrones_busqueda", ""))
            match_rows = []
            for c in matches:
                name = c.get("name") or "Sin nombre"
                match_rows.append({
                    "canvas_course_id": c.get("id"),
                    "nombre_aula_canvas": name,
                    "course_code": c.get("course_code"),
                    "seccion": parse_section_from_canvas_name(name),
                    "periodo": infer_period_from_canvas_name(name, periodo),
                    "total_estudiantes": c.get("total_students"),
                    "estado": c.get("workflow_state"),
                })
            matches_df = pd.DataFrame(match_rows)
            st.subheader("Aulas/secciones Canvas detectadas")
            if matches_df.empty:
                st.warning("No se encontraron aulas con los patrones configurados. Puedes cambiar al modo 'Cualquier curso de Canvas'.")
            else:
                st.dataframe(matches_df, use_container_width=True, height=300)
                options = {f'{r["nombre_aula_canvas"]} | ID: {r["canvas_course_id"]}': r for _, r in matches_df.iterrows()}
                selected = st.multiselect(
                    "Seleccione las aulas/secciones que se unificarán para este curso",
                    options=list(options.keys()),
                    default=list(options.keys()),
                )
                selected_meta = [dict(options[x]) for x in selected]
                st.session_state["selected_course_labels"] = selected
                st.session_state["selected_course_ids"] = [int(m["canvas_course_id"]) for m in selected_meta]
                st.session_state["selected_aulas_metadata"] = selected_meta
                if selected_meta:
                    st.success(f"Se seleccionaron {len(selected_meta)} aula(s)/sección(es).")
                    if st.button("Guardar relación curso-secciones en Supabase"):
                        cid = selected_program.get("id")
                        if not cid:
                            st.warning("Primero carga el catálogo desde Supabase para obtener el ID del curso.")
                        else:
                            ok, result = upsert_canvas_classrooms(int(cid), selected_meta)
                            if ok:
                                st.success("Relación curso-secciones guardada en Supabase.")
                            else:
                                st.error("No se pudo guardar la relación en Supabase.")
                                st.write(result)
    else:
        if not courses:
            st.info("Carga los cursos desde Canvas con el botón superior para ver todas las opciones disponibles.")
            st.stop()

        periodo = st.text_input("Periodo/cohorte del análisis", value=st.session_state.get("selected_periodo", "2026-1"), key="periodo_cualquier_curso")
        st.session_state["selected_periodo"] = periodo.strip() or "Sin periodo"
        filtro = st.text_input("Buscar curso por nombre o código", value="", key="filtro_cualquier_curso")

        all_rows = []
        for c in courses:
            name = c.get("name") or "Sin nombre"
            code = c.get("course_code") or ""
            if filtro and filtro.lower() not in f"{name} {code}".lower():
                continue
            all_rows.append({
                "canvas_course_id": c.get("id"),
                "nombre_aula_canvas": name,
                "course_code": code,
                "seccion": parse_section_from_canvas_name(name),
                "periodo": infer_period_from_canvas_name(name, periodo),
                "total_estudiantes": c.get("total_students"),
                "estado": c.get("workflow_state"),
            })
        all_df = pd.DataFrame(all_rows)
        st.dataframe(all_df, use_container_width=True, height=320)
        options = {f'{r["nombre_aula_canvas"]} | {r["course_code"]} | ID: {r["canvas_course_id"]}': r for _, r in all_df.iterrows()}
        selected = st.multiselect("Seleccione uno o varios cursos/aulas Canvas", options=list(options.keys()), key="all_canvas_courses_selection")

        default_name = ""
        if selected:
            default_name = str(options[selected[0]]["nombre_aula_canvas"])
        consolidated_name = st.text_input(
            "Nombre consolidado para reportes",
            value=default_name,
            help="Puedes conservar el nombre del curso o escribir un nombre común cuando selecciones varias secciones.",
        )

        if selected:
            selected_meta = [dict(options[x]) for x in selected]
            st.session_state["selected_program_course"] = {
                "nombre_curso": consolidated_name or default_name or "Curso Canvas",
                "nombre_corto": "CANVAS",
                "patrones_busqueda": "",
                "periodo_default": periodo,
                "estado": "Activo",
            }
            st.session_state["selected_program_course_id"] = None
            st.session_state["course_consolidated_name"] = consolidated_name or default_name or "Curso Canvas"
            st.session_state["selected_course_labels"] = selected
            st.session_state["selected_course_ids"] = [int(m["canvas_course_id"]) for m in selected_meta]
            st.session_state["selected_aulas_metadata"] = selected_meta
            st.success(f"Selección aplicada: {len(selected_meta)} curso(s)/aula(s) Canvas.")
            st.caption("Esta modalidad utiliza la misma base y permite guardar cortes con curso_programa_id vacío, sin alterar el esquema de Supabase.")

# -------------------------------------------------------------------
# 4. Diagnóstico Canvas
# -------------------------------------------------------------------
elif menu == "4. Diagnóstico Canvas":
    st.header("4. Diagnóstico de permisos y endpoints de Canvas")
    selected_ids = st.session_state.get("selected_course_ids", [])
    selected_labels = st.session_state.get("selected_course_labels", [])
    if not selected_ids:
        st.warning("Primero selecciona el curso y sus aulas/secciones en el menú 3.")
        st.stop()
    options_diag = {label: cid for label, cid in zip(selected_labels, selected_ids)}
    selected_label_diag = st.selectbox("Seleccione un aula/sección para diagnosticar", options=list(options_diag.keys()))
    selected_course_diag = options_diag[selected_label_diag]
    st.code(selected_label_diag)
    if st.button("Ejecutar diagnóstico Canvas"):
        with st.spinner("Probando endpoints de Canvas..."):
            results, details = run_canvas_diagnostics(selected_course_diag)
        diag_df = pd.DataFrame(results)
        st.dataframe(diag_df, use_container_width=True, height=360)
        disponibles = int((diag_df["estado"] == "Disponible").sum())
        no_disponibles = int((diag_df["estado"] != "Disponible").sum())
        c1, c2 = st.columns(2)
        c1.success(f"Recursos disponibles: {disponibles}")
        c2.warning(f"Recursos no disponibles: {no_disponibles}")
        with st.expander("Ver detalles técnicos devueltos por Canvas"):
            st.caption("No se muestra el token. Solo se presentan respuestas o errores del API.")
            st.json(details)

# -------------------------------------------------------------------
# 5. Carga académica
# -------------------------------------------------------------------
elif menu == "5. Carga académica":
    st.header("5. Carga académica desde Canvas")
    selected_ids = st.session_state.get("selected_course_ids", [])
    selected_meta = st.session_state.get("selected_aulas_metadata", [])
    if not selected_ids:
        st.warning("Primero selecciona aulas/secciones en el menú 3.")
        st.stop()
    st.write("Curso académico:", st.session_state.get("course_consolidated_name"))
    st.write("Periodo:", st.session_state.get("selected_periodo"))
    st.dataframe(pd.DataFrame(selected_meta), use_container_width=True)
    if st.button("Cargar datos académicos desde Canvas"):
        datasets = []
        with st.spinner("Cargando estudiantes, actividades, módulos y entregas..."):
            for meta in selected_meta:
                course_id = int(meta["canvas_course_id"])
                course_name = meta["nombre_aula_canvas"]
                ok, payload = collect_course_dataset(course_id, course_name)
                if ok:
                    payload["program_course"] = st.session_state.get("selected_program_course")
                    payload["periodo"] = st.session_state.get("selected_periodo")
                    payload["seccion"] = meta.get("seccion")
                    datasets.append(payload)
                    st.success(f"Datos cargados: {course_name}")
                    if payload.get("submissions_warning"):
                        st.warning(f"{course_name}: {payload.get('submissions_warning')}")
                else:
                    st.error(f"No se pudo cargar {course_name}")
                    st.write(payload)
        st.session_state["datasets"] = datasets
        raw_df = consolidate_datasets(datasets)
        if not raw_df.empty:
            raw_df["curso_programa"] = st.session_state.get("course_consolidated_name")
            raw_df["nombre_corto"] = (st.session_state.get("selected_program_course") or {}).get("nombre_corto")
            raw_df["periodo"] = st.session_state.get("selected_periodo")
        st.session_state["student_metrics_df"] = raw_df
        st.success(f"Carga completada. Se consolidaron {len(raw_df)} registros de estudiantes.")
        st.dataframe(raw_df, use_container_width=True, height=360)

# -------------------------------------------------------------------
# 6. Análisis Fase 5
# -------------------------------------------------------------------
elif menu == "6. Análisis Fase 5":
    st.header("6. Análisis de avance, brecha y riesgo académico")
    raw_df = st.session_state.get("student_metrics_df", pd.DataFrame())
    if raw_df.empty:
        st.warning("Primero realiza la carga académica en el menú 5.")
        st.stop()
    st.subheader("Parámetros del corte académico")
    today = date.today()
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        fecha_inicio_curso = st.date_input("Fecha de inicio del curso", value=today - timedelta(days=21))
    with c2:
        fecha_fin_curso = st.date_input("Fecha de finalización del curso", value=today + timedelta(days=21))
    with c3:
        fecha_corte = st.date_input("Fecha de corte", value=today)
    with c4:
        dias_inactividad = st.number_input("Días para alerta de inactividad", min_value=1, max_value=30, value=5)
    if st.button("Calcular análisis Fase 5"):
        df = add_expected_gap_and_risk(raw_df, fecha_inicio_curso, fecha_fin_curso, fecha_corte, int(dias_inactividad))
        df["curso_programa"] = st.session_state.get("course_consolidated_name")
        df["nombre_corto"] = (st.session_state.get("selected_program_course") or {}).get("nombre_corto")
        df["periodo"] = st.session_state.get("selected_periodo")
        summary = build_summary(df)
        st.session_state["student_metrics_df"] = df
        st.session_state["summary"] = summary
        st.session_state["fase3_params"] = {
            "fecha_inicio_curso": str(fecha_inicio_curso),
            "fecha_fin_curso": str(fecha_fin_curso),
            "fecha_corte": str(fecha_corte),
            "dias_inactividad": int(dias_inactividad),
        }
        st.success("Análisis Fase 5 calculado correctamente.")
    df = st.session_state.get("student_metrics_df", pd.DataFrame())
    if "nivel_riesgo" in df.columns:
        summary = st.session_state.get("summary") or build_summary(df)
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            metric_card("Estudiantes", summary["total_estudiantes"])
        with m2:
            metric_card("Avance esperado", f'{summary["avance_esperado_promedio"]}%')
        with m3:
            metric_card("Avance real", f'{summary["avance_real_promedio"]}%')
        with m4:
            metric_card("Brecha", f'{summary["brecha_promedio"]}%')
        st.subheader("Ranking de causas de riesgo")
        rank_df = risk_ranking(df)
        st.dataframe(rank_df, use_container_width=True)
        if not rank_df.empty:
            st.bar_chart(rank_df.set_index("causa_riesgo")["cantidad"])
        st.subheader("Comparación por aula/sección")
        sec_df = section_comparison(df)
        st.dataframe(sec_df, use_container_width=True)
        st.subheader("Base individual con riesgo")
        st.dataframe(df, use_container_width=True, height=420)
        st.download_button("Descargar base individual CSV", data=df.to_csv(index=False).encode("utf-8-sig"), file_name="base_individual_riesgo_ave.csv", mime="text/csv")
    else:
        st.info("Configura los parámetros y presiona 'Calcular análisis Fase 5'.")

# -------------------------------------------------------------------
# 7. Guardar corte histórico
# -------------------------------------------------------------------
elif menu == "7. Guardar corte histórico":
    st.header("7. Guardar corte histórico en Supabase")
    df = st.session_state.get("student_metrics_df", pd.DataFrame())
    if df.empty or "nivel_riesgo" not in df.columns:
        st.warning("Primero calcula el análisis Fase 5 en el menú 6.")
        st.stop()
    params = st.session_state.get("fase3_params", {})
    selected_meta = st.session_state.get("selected_aulas_metadata", [])
    program = st.session_state.get("selected_program_course") or {}
    course_name = st.session_state.get("course_consolidated_name") or program.get("nombre_curso") or "Curso consolidado AVE"
    periodo = st.session_state.get("selected_periodo")
    c1, c2 = st.columns(2)
    with c1:
        nombre_reporte = st.text_input("Nombre del reporte", value=f"Corte {course_name} {periodo} - {date.today().isoformat()}")
        usuario_generador = st.text_input("Usuario generador", value="Asesor Académico AVE")
    with c2:
        fecha_inicio_analisis = st.date_input("Inicio del rango analizado", value=date.today() - timedelta(days=7))
        fecha_fin_analisis = st.date_input("Fin del rango analizado", value=date.today())
    st.info("Antes de guardar, ejecuta `database/schema_fase5.sql` en la nueva base de Supabase.")
    if st.button("Guardar corte en Supabase"):
        aulas_canvas = selected_meta
        summary = st.session_state.get("summary") or build_summary(df)
        keep_cols = [
            "canvas_course_id", "curso_aula", "curso_programa", "nombre_corto", "periodo", "canvas_user_id", "nombre", "correo", "section_id", "estado_inscripcion",
            "ultimo_ingreso", "ultima_entrega", "ultima_actividad", "dias_sin_actividad", "tiempo_total_min",
            "actividades_total", "actividades_completadas", "actividades_pendientes", "avance_real_pct", "avance_esperado_pct",
            "brecha_pct", "modulo_maximo", "modulo_maximo_nombre", "estado_base", "puntaje_riesgo", "nivel_riesgo",
            "causa_principal_riesgo", "causas_riesgo", "recomendacion",
        ]
        rows = df[[c for c in keep_cols if c in df.columns]].to_dict(orient="records")
        ok, result = save_report_snapshot(
            nombre_reporte=nombre_reporte,
            curso_consolidado=course_name,
            fecha_inicio_analisis=str(fecha_inicio_analisis),
            fecha_fin_analisis=str(fecha_fin_analisis),
            fecha_inicio_curso=params.get("fecha_inicio_curso", str(fecha_inicio_analisis)),
            fecha_fin_curso=params.get("fecha_fin_curso", str(fecha_fin_analisis)),
            aulas_canvas=aulas_canvas,
            resumen=summary,
            student_rows=rows,
            usuario_generador=usuario_generador,
            curso_programa_id=program.get("id"),
            nombre_corto=program.get("nombre_corto"),
            periodo=periodo,
        )
        if ok:
            st.session_state["last_saved_report_id"] = result.get("reporte_id")
            st.success(f"Corte guardado correctamente. ID de reporte: {result.get('reporte_id')}. Estudiantes guardados: {result.get('estudiantes_guardados')}.")
        else:
            st.error("No se pudo guardar el corte histórico.")
            st.write(result)
    st.subheader("Comparar con reporte anterior")
    if st.button("Buscar reporte anterior en Supabase"):
        ok, previous = get_previous_report(course_name, st.session_state.get("last_saved_report_id"), program.get("id"), periodo)
        if ok:
            st.success(f"Reporte anterior encontrado: {previous.get('nombre_reporte')}")
            prev_summary = previous.get("resumen") or {}
            current = st.session_state.get("summary") or build_summary(df)
            comp = pd.DataFrame([
                {"indicador": "Avance real promedio", "anterior": prev_summary.get("avance_real_promedio"), "actual": current.get("avance_real_promedio")},
                {"indicador": "Brecha promedio", "anterior": prev_summary.get("brecha_promedio"), "actual": current.get("brecha_promedio")},
                {"indicador": "Riesgo alto", "anterior": prev_summary.get("riesgo_alto"), "actual": current.get("riesgo_alto")},
                {"indicador": "Nunca ingresó", "anterior": prev_summary.get("nunca_ingreso"), "actual": current.get("nunca_ingreso")},
            ])
            st.dataframe(comp, use_container_width=True)
        else:
            st.warning(previous)

# -------------------------------------------------------------------
# 8. Dashboard ejecutivo
# -------------------------------------------------------------------
elif menu == "8. Dashboard ejecutivo":
    st.header("8. Dashboard ejecutivo")
    df = st.session_state.get("student_metrics_df", pd.DataFrame())
    if df.empty or "nivel_riesgo" not in df.columns:
        st.warning("Primero calcula el análisis Fase 5 en el menú 6.")
        st.stop()
    summary = st.session_state.get("summary") or build_summary(df)
    st.subheader(f"{st.session_state.get('course_consolidated_name')} | {st.session_state.get('selected_periodo')}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total estudiantes", summary["total_estudiantes"])
    c2.metric("Avance real promedio", f'{summary["avance_real_promedio"]}%')
    c3.metric("Avance esperado", f'{summary["avance_esperado_promedio"]}%')
    c4.metric("Brecha promedio", f'{summary["brecha_promedio"]}%')
    st.subheader("Distribución de riesgo")
    risk_dist = df["nivel_riesgo"].value_counts().reindex(["Bajo", "Medio", "Alto"]).fillna(0).astype(int)
    st.bar_chart(risk_dist)
    st.subheader("Estudiantes en riesgo alto")
    high = df[df["nivel_riesgo"] == "Alto"].sort_values(["puntaje_riesgo", "brecha_pct"], ascending=False)
    cols = ["nombre", "correo", "curso_aula", "avance_real_pct", "avance_esperado_pct", "brecha_pct", "dias_sin_actividad", "causa_principal_riesgo", "recomendacion"]
    st.dataframe(high[[c for c in cols if c in high.columns]], use_container_width=True, height=360)

# -------------------------------------------------------------------
# 9. Reporte PDF ejecutivo
# -------------------------------------------------------------------
elif menu == "9. Reporte ejecutivo PDF y Excel":
    st.header("9. Reporte ejecutivo PDF y Excel")
    df = st.session_state.get("student_metrics_df", pd.DataFrame())
    if df.empty or "nivel_riesgo" not in df.columns:
        st.warning("Primero calcula el análisis Fase 5 en el menú 6.")
        st.stop()
    summary = st.session_state.get("summary") or build_summary(df)
    params = st.session_state.get("fase3_params", {})
    course_name = st.session_state.get("course_consolidated_name") or "Curso consolidado AVE"
    periodo = st.session_state.get("selected_periodo")
    program = st.session_state.get("selected_program_course") or {}
    nombre_reporte_pdf = st.text_input("Nombre del reporte PDF", value=f"Reporte ejecutivo {course_name} {periodo} - {date.today().isoformat()}")
    usuario_generador_pdf = st.text_input("Responsable / usuario generador", value="Ing. Christian Pocol - Asesor Académico AVE")
    c1, c2 = st.columns(2)
    with c1:
        fecha_inicio_pdf = st.date_input("Inicio del rango del PDF", value=date.today() - timedelta(days=7))
    with c2:
        fecha_fin_pdf = st.date_input("Fin del rango del PDF", value=date.today())
    incluir_tendencia = st.checkbox("Incluir tendencia respecto al reporte anterior del mismo curso/periodo", value=True)
    previous_report_pdf = None
    if incluir_tendencia:
        ok_prev, prev = get_previous_report(course_name, st.session_state.get("last_saved_report_id"), program.get("id"), periodo)
        if ok_prev:
            previous_report_pdf = prev
            st.success(f"Se incluirá tendencia con el reporte anterior: {prev.get('nombre_reporte')}")
        else:
            st.info("No se encontró reporte anterior para este curso/periodo.")
    col_pdf, col_excel = st.columns(2)
    with col_pdf:
        if st.button("Generar PDF ejecutivo avanzado"):
            pdf_bytes = generate_executive_pdf(
                df=df,
                summary=summary,
                course_name=f"{course_name} | {periodo}",
                report_name=nombre_reporte_pdf,
                fecha_inicio_analisis=str(fecha_inicio_pdf),
                fecha_fin_analisis=str(fecha_fin_pdf),
                fecha_corte=params.get("fecha_corte", str(fecha_fin_pdf)),
                usuario_generador=usuario_generador_pdf,
                aulas_canvas=st.session_state.get("selected_aulas_metadata", []),
                logo_path="assets/logo_ave.jpg",
                previous_report=previous_report_pdf,
            )
            st.session_state["last_pdf_bytes"] = pdf_bytes
            st.success("PDF ejecutivo avanzado generado correctamente.")
    with col_excel:
        if st.button("Generar Excel ejecutivo"):
            excel_bytes = generate_executive_excel(
                df=df,
                summary=summary,
                course_name=f"{course_name} | {periodo}",
                report_name=nombre_reporte_pdf,
                fecha_inicio_analisis=str(fecha_inicio_pdf),
                fecha_fin_analisis=str(fecha_fin_pdf),
                fecha_corte=params.get("fecha_corte", str(fecha_fin_pdf)),
                usuario_generador=usuario_generador_pdf,
                aulas_canvas=st.session_state.get("selected_aulas_metadata", []),
                previous_report=previous_report_pdf,
            )
            st.session_state["last_executive_excel_bytes"] = excel_bytes
            st.success("Excel ejecutivo generado correctamente.")
    safe_name = (nombre_reporte_pdf or "reporte_ejecutivo_ave").replace(" ", "_").replace("/", "-")
    d1, d2 = st.columns(2)
    with d1:
        if st.session_state.get("last_pdf_bytes"):
            st.download_button("Descargar reporte ejecutivo PDF", data=st.session_state["last_pdf_bytes"], file_name=f"{safe_name}.pdf", mime="application/pdf")
    with d2:
        if st.session_state.get("last_executive_excel_bytes"):
            st.download_button("Descargar reporte ejecutivo Excel", data=st.session_state["last_executive_excel_bytes"], file_name=f"{safe_name}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# -------------------------------------------------------------------
# 10. Reporte de pendientes
# -------------------------------------------------------------------
elif menu == "10. Reporte de estudiantes pendientes PDF y Excel":
    st.header("10. Reporte de estudiantes pendientes y sin ingreso - PDF y Excel")
    df = st.session_state.get("student_metrics_df", pd.DataFrame())
    if df.empty or "nivel_riesgo" not in df.columns:
        st.warning("Primero calcula el análisis Fase 5 en el menú 6.")
        st.stop()
    summary = st.session_state.get("summary") or build_summary(df)
    params = st.session_state.get("fase3_params", {})
    course_name = st.session_state.get("course_consolidated_name") or "Curso consolidado AVE"
    periodo = st.session_state.get("selected_periodo")
    nombre_reporte_pend = st.text_input("Nombre del reporte de pendientes", value=f"Reporte pendientes {course_name} {periodo} - {date.today().isoformat()}")
    usuario_generador_pend = st.text_input("Responsable / usuario generador", value="Ing. Christian Pocol - Asesor Académico AVE", key="usuario_generador_pendientes")
    c1, c2 = st.columns(2)
    with c1:
        fecha_inicio_pend = st.date_input("Inicio del rango", value=date.today() - timedelta(days=7), key="fecha_inicio_pendientes")
    with c2:
        fecha_fin_pend = st.date_input("Fin del rango", value=date.today(), key="fecha_fin_pendientes")
    preview = df.copy()
    mask = preview.get("nunca_ingreso", False).astype(bool) | preview.get("ingreso_no_inicio", False).astype(bool)
    if "actividades_pendientes" in preview.columns:
        mask = mask | (pd.to_numeric(preview["actividades_pendientes"], errors="coerce").fillna(0) > 0)
    if "brecha_pct" in preview.columns:
        mask = mask | (pd.to_numeric(preview["brecha_pct"], errors="coerce").fillna(0) >= 15)
    if "nivel_riesgo" in preview.columns:
        mask = mask | preview["nivel_riesgo"].astype(str).isin(["Alto", "Medio"])
    preview = preview[mask].copy()
    st.metric("Estudiantes incluidos", len(preview))
    cols = ["nombre", "correo", "curso_aula", "estado_base", "avance_real_pct", "avance_esperado_pct", "brecha_pct", "actividades_pendientes", "ultima_actividad", "causa_principal_riesgo", "recomendacion"]
    st.dataframe(preview[[c for c in cols if c in preview.columns]].head(100), use_container_width=True, height=340)
    col_pdf, col_excel = st.columns(2)
    with col_pdf:
        if st.button("Generar PDF de estudiantes pendientes"):
            pdf_bytes = generate_pending_students_pdf(
                df=df,
                summary=summary,
                course_name=f"{course_name} | {periodo}",
                report_name=nombre_reporte_pend,
                fecha_inicio_analisis=str(fecha_inicio_pend),
                fecha_fin_analisis=str(fecha_fin_pend),
                fecha_corte=params.get("fecha_corte", str(fecha_fin_pend)),
                usuario_generador=usuario_generador_pend,
                aulas_canvas=st.session_state.get("selected_aulas_metadata", []),
                logo_path="assets/logo_ave.jpg",
            )
            st.session_state["last_pending_pdf_bytes"] = pdf_bytes
            st.success("PDF de estudiantes pendientes generado correctamente.")
    with col_excel:
        if st.button("Generar Excel de estudiantes pendientes"):
            excel_bytes = generate_pending_students_excel(
                df=df,
                summary=summary,
                course_name=f"{course_name} | {periodo}",
                report_name=nombre_reporte_pend,
                fecha_inicio_analisis=str(fecha_inicio_pend),
                fecha_fin_analisis=str(fecha_fin_pend),
                fecha_corte=params.get("fecha_corte", str(fecha_fin_pend)),
                usuario_generador=usuario_generador_pend,
                aulas_canvas=st.session_state.get("selected_aulas_metadata", []),
            )
            st.session_state["last_pending_excel_bytes"] = excel_bytes
            st.success("Excel de estudiantes pendientes generado correctamente.")
    safe_name = (nombre_reporte_pend or "reporte_estudiantes_pendientes_ave").replace(" ", "_").replace("/", "-")
    d1, d2 = st.columns(2)
    with d1:
        if st.session_state.get("last_pending_pdf_bytes"):
            st.download_button("Descargar reporte de estudiantes pendientes PDF", data=st.session_state["last_pending_pdf_bytes"], file_name=f"{safe_name}.pdf", mime="application/pdf")
    with d2:
        if st.session_state.get("last_pending_excel_bytes"):
            st.download_button("Descargar reporte de estudiantes pendientes Excel", data=st.session_state["last_pending_excel_bytes"], file_name=f"{safe_name}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# -------------------------------------------------------------------
# 11. Resumen
# -------------------------------------------------------------------
elif menu == "11. Resumen de Fase 5":
    st.header("11. Resumen de Fase 5")
    checklist = pd.DataFrame([
        {"Elemento": "Catálogo centralizado de cursos académicos", "Estado": "Implementado"},
        {"Elemento": "Patrones automáticos de búsqueda Canvas", "Estado": "Implementado"},
        {"Elemento": "Selección automática de secciones/aulas", "Estado": "Implementado"},
        {"Elemento": "Separación por curso, periodo, aula Canvas y corte", "Estado": "Implementado"},
        {"Elemento": "Guardado histórico sin sobreescritura", "Estado": "Implementado"},
        {"Elemento": "Comparación con reporte anterior del mismo curso/periodo", "Estado": "Implementado"},
        {"Elemento": "PDF ejecutivo y reporte operativo de pendientes", "Estado": "Conservado"},
        {"Elemento": "Exportación Excel ejecutiva y de estudiantes pendientes", "Estado": "Implementado"},
        {"Elemento": "Selección directa de cualquier curso disponible en Canvas", "Estado": "Implementado"},
    ])
    st.dataframe(checklist, use_container_width=True)
    st.info("Para una base nueva, ejecuta `database/schema_fase5.sql` en Supabase antes de guardar cortes históricos.")
