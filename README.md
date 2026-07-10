# Plataforma Académica AVE UVG - Fase 5

Esta versión implementa una estructura centralizada para analizar varios cursos AVE sin sobrescribir información.

## Cambios principales de Fase 5

- Catálogo centralizado de cursos académicos.
- Cursos base incluidos:
  - Matemática
  - Fundamentos de la Comunicación
  - Iniciando tu Experiencia Virtual
- Detección automática de aulas/secciones Canvas mediante patrones de búsqueda.
- Separación lógica por:
  - curso académico
  - periodo/cohorte
  - aula/sección Canvas
  - reporte o corte histórico
  - estudiante
- Guardado histórico en Supabase sin sobrescritura.
- Reporte PDF ejecutivo y reporte de estudiantes pendientes conservados.

## Configuración

1. Instalar dependencias:

```bash
pip install -r requirements.txt
```

2. Crear archivo `.streamlit/secrets.toml` a partir de `.streamlit/secrets.toml.example`.

```toml
[supabase]
url = "https://TU-PROYECTO.supabase.co"
key = "TU_SERVICE_ROLE_KEY"
```

3. Ejecutar en Supabase el archivo:

```text
database/schema_fase5.sql
```

Se recomienda usar una base nueva para esta fase si deseas probar la estructura limpia.

4. Ejecutar la aplicación:

```bash
streamlit run app.py
```

## Flujo sugerido

1. Configuración: ingresar token Canvas y probar Supabase.
2. Catálogo de cursos: sincronizar cursos base con Supabase.
3. Selección automática: escoger el curso académico y detectar secciones Canvas.
4. Carga académica: traer estudiantes, actividades, módulos y entregas.
5. Análisis Fase 5: calcular avance, brecha y riesgo.
6. Guardar corte histórico: almacenar resultados en Supabase.
7. Generar reportes PDF.

## Nota importante

No se recomienda crear tres bases de datos separadas. Esta versión utiliza una sola base centralizada, pero cada registro queda asociado a su curso, periodo, aula Canvas y corte histórico. Esto permite comparar cursos más adelante sin mezclar ni sobrescribir estudiantes.

## Actualización: cursos ilimitados y exportación Excel

- En **Selección automática de secciones** ahora puede elegirse **Cualquier curso de Canvas**, buscarlo por nombre o código y consolidar una o varias aulas/secciones sin cambiar el esquema de Supabase.
- El reporte ejecutivo puede descargarse en **PDF y Excel**.
- El reporte de estudiantes pendientes puede descargarse en **PDF y Excel**.
- La exportación Excel requiere `xlsxwriter`, incluido en `requirements.txt`.
