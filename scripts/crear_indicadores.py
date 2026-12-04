from pathlib import Path
from datetime import datetime
import shutil
import plotly

raiz = Path(__file__).resolve().parents[1]
app_py = raiz / "app.py"
templates = raiz / "dashboard" / "templates"
js_dir = raiz / "dashboard" / "static" / "js"
css_dir = raiz / "dashboard" / "static" / "css"

for carpeta in (templates, js_dir, css_dir):
    carpeta.mkdir(parents=True, exist_ok=True)

contenido = app_py.read_text(encoding="utf-8")

if '@app.route("/api/indicadores")' in contenido:
    raise SystemExit("La API de indicadores ya existe. No se realizaron cambios.")

if '@app.route("/indicadores")' in contenido:
    raise SystemExit("La página de indicadores ya existe. No se realizaron cambios.")

if 'if __name__ == "__main__":' not in contenido:
    raise SystemExit("No se encontró el bloque principal de app.py.")

marca = 'if __name__ == "__main__":'

rutas = r'''
@app.route("/api/indicadores")
def api_indicadores():
    campo = request.args.get("fecha_campo", "fecha_emision").strip()
    if campo not in ("fecha_emision", "fecha_ingreso"):
        return jsonify({"error": "Campo de fecha no válido"}), 400

    with conectar() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM registros"
        ).fetchone()[0]

        fechas = db.execute(
            f"""
            SELECT
                COUNT(*) AS con_fecha,
                MIN(substr({campo}, 7, 4) || '-' ||
                    substr({campo}, 4, 2) || '-' ||
                    substr({campo}, 1, 2)) AS fecha_minima,
                MAX(substr({campo}, 7, 4) || '-' ||
                    substr({campo}, 4, 2) || '-' ||
                    substr({campo}, 1, 2)) AS fecha_maxima
            FROM registros
            WHERE length(trim({campo})) = 10
              AND substr({campo}, 3, 1) = '/'
              AND substr({campo}, 6, 1) = '/'
              AND substr({campo}, 7, 4) GLOB '[0-9][0-9][0-9][0-9]'
            """
        ).fetchone()

        tipos = db.execute("""
            SELECT
                CASE
                    WHEN REPLACE(UPPER(TRIM(tipo_documento)), ' ', '') = 'OF-DEAM'
                    THEN 'OF-DEAM'
                    ELSE TRIM(tipo_documento)
                END AS etiqueta,
                COUNT(*) AS total
            FROM registros
            WHERE TRIM(COALESCE(tipo_documento, '')) <> ''
            GROUP BY etiqueta
            ORDER BY total DESC
        """).fetchall()

        decisiones = db.execute("""
            SELECT TRIM(decision_administrativa) AS etiqueta,
                   COUNT(*) AS total
            FROM registros
            WHERE TRIM(COALESCE(decision_administrativa, '')) <> ''
            GROUP BY etiqueta
            ORDER BY total DESC
        """).fetchall()

        departamentos = db.execute("""
            SELECT TRIM(departamento) AS etiqueta,
                   COUNT(*) AS total
            FROM registros
            WHERE TRIM(COALESCE(departamento, '')) <> ''
            GROUP BY etiqueta
            ORDER BY total DESC
        """).fetchall()

        evolucion = db.execute(f"""
            SELECT
                substr({campo}, 7, 4) || '-' ||
                substr({campo}, 4, 2) AS periodo,
                COUNT(*) AS total
            FROM registros
            WHERE length(trim({campo})) = 10
              AND substr({campo}, 3, 1) = '/'
              AND substr({campo}, 6, 1) = '/'
              AND substr({campo}, 7, 4) GLOB '[0-9][0-9][0-9][0-9]'
              AND substr({campo}, 4, 2) BETWEEN '01' AND '12'
            GROUP BY periodo
            ORDER BY periodo
        """).fetchall()

    con_fecha = fechas["con_fecha"]

    return jsonify({
        "total_registros": total,
        "campo_fecha": campo,
        "fechas_con_dato": con_fecha,
        "fechas_sin_dato": total - con_fecha,
        "fecha_minima": fechas["fecha_minima"],
        "fecha_maxima": fechas["fecha_maxima"],
        "tipos_documento": [dict(f) for f in tipos],
        "decisiones": [dict(f) for f in decisiones],
        "departamentos": [dict(f) for f in departamentos],
        "evolucion": [dict(f) for f in evolucion]
    })


@app.route("/indicadores")
def pagina_indicadores():
    return render_template("indicadores.html")


'''

copia = app_py.with_name(
    f"app_antes_indicadores_{datetime.now():%Y%m%d_%H%M%S}.py"
)
shutil.copy2(app_py, copia)
app_py.write_text(contenido.replace(marca, rutas + marca, 1), encoding="utf-8")
print("COPIA:", copia.name)

html = r'''<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Indicadores | Matriz DGAAM</title>
    <link rel="stylesheet" href="{{ url_for('static', filename='css/app.css') }}">
    <link rel="stylesheet" href="{{ url_for('static', filename='css/indicadores.css') }}">
</head>
<body>
<div class="layout">
    <aside class="sidebar">
        <div class="brand">
            <div class="brand-mark">M</div>
            <div><strong>MINEM</strong><span>DGAAM</span></div>
        </div>
        <div class="nav-label">PLATAFORMA</div>
        <nav>
            <a class="nav-link" href="/"><span>▦</span> Panel general</a>
            <a class="nav-link" href="/registros"><span>▤</span> Registros documentales</a>
            <a class="nav-link active" href="/indicadores"><span>▥</span> Indicadores</a>
        </nav>
        <div class="sidebar-footer">
            <span class="status-dot"></span>
            Base de datos local
            <small>Plataforma DGAAM</small>
        </div>
    </aside>

    <main class="main">
        <header class="topbar">
            <div>
                <div class="eyebrow">MINISTERIO DE ENERGÍA Y MINAS</div>
                <div class="page-title">Gestión documental</div>
            </div>
            <a class="back-link" href="/registros">Consultar registros</a>
        </header>

        <section class="indicators-content">
            <div class="indicators-heading">
                <div>
                    <div class="eyebrow">DIRECCIÓN GENERAL DE ASUNTOS AMBIENTALES MINEROS</div>
                    <h1>Indicadores documentales</h1>
                    <p>Caracterización y distribución de los registros de la matriz DGAAM.</p>
                </div>
                <div class="date-selector">
                    <label for="campoFecha">Evolución según</label>
                    <select id="campoFecha">
                        <option value="fecha_emision">Fecha de emisión</option>
                        <option value="fecha_ingreso">Fecha de ingreso</option>
                    </select>
                </div>
            </div>

            <div id="estadoCarga" class="loading-indicators">Cargando indicadores...</div>

            <div id="contenidoIndicadores" hidden>
                <div class="coverage-grid">
                    <article class="coverage-card">
                        <span>Total de registros</span>
                        <strong id="totalRegistros">—</strong>
                        <small>En la matriz documental</small>
                    </article>
                    <article class="coverage-card">
                        <span>Registros con fecha</span>
                        <strong id="fechasConDato">—</strong>
                        <small id="porcentajeFechas">—</small>
                    </article>
                    <article class="coverage-card">
                        <span>Registros sin fecha</span>
                        <strong id="fechasSinDato">—</strong>
                        <small id="campoConsultado">—</small>
                    </article>
                    <article class="coverage-card">
                        <span>Periodo disponible</span>
                        <strong id="periodoDisponible">—</strong>
                        <small>Según la fecha seleccionada</small>
                    </article>
                </div>

                <div class="charts-grid">
                    <article class="chart-panel">
                        <h2>Documentos por tipo</h2>
                        <div id="graficoTipos" class="chart-area"></div>
                    </article>
                    <article class="chart-panel">
                        <h2>Evolución mensual</h2>
                        <div id="graficoEvolucion" class="chart-area"></div>
                    </article>
                    <article class="chart-panel">
                        <h2>Decisión administrativa</h2>
                        <div id="graficoDecisiones" class="chart-area"></div>
                    </article>
                    <article class="chart-panel">
                        <h2>Distribución por departamento</h2>
                        <div id="graficoDepartamentos" class="chart-area"></div>
                    </article>
                </div>
                <p class="data-note">
                    Los gráficos se calculan sobre los registros disponibles.
                    Los valores originales de las decisiones administrativas se conservan.
                    La evolución mensual considera únicamente registros con fecha válida.
                </p>
            </div>
            <footer>MINEM · DGAAM · Plataforma de Gestión Documental</footer>
        </section>
    </main>
</div>
<script src="{{ url_for('static', filename='js/plotly.min.js') }}"></script>
<script src="{{ url_for('static', filename='js/indicadores.js') }}"></script>
</body>
</html>
'''
(templates / "indicadores.html").write_text(html, encoding="utf-8")
print("CREADO: dashboard/templates/indicadores.html")

js = r'''const formatoNumero = valor =>
    Number(valor || 0).toLocaleString("es-PE");

const layoutBase = {
    autosize: true,
    margin: { l: 150, r: 25, t: 15, b: 45 },
    font: { family: "Arial, sans-serif", color: "#344054", size: 12 },
    paper_bgcolor: "white",
    plot_bgcolor: "white",
    xaxis: { gridcolor: "#edf0f4", automargin: true },
    yaxis: { automargin: true },
    showlegend: false
};

function dibujarBarras(id, filas, horizontal = true) {
    const datos = [{
        type: "bar",
        orientation: horizontal ? "h" : "v",
        x: horizontal ? filas.map(x => x.total) : filas.map(x => x.etiqueta),
        y: horizontal ? filas.map(x => x.etiqueta) : filas.map(x => x.total),
        text: filas.map(x => formatoNumero(x.total)),
        textposition: "auto",
        hovertemplate: horizontal
            ? "%{y}<br>Registros: %{x:,}<extra></extra>"
            : "%{x}<br>Registros: %{y:,}<extra></extra>"
    }];

    const layout = {
        ...layoutBase,
        margin: { ...layoutBase.margin, l: horizontal ? 155 : 55 },
        xaxis: { ...layoutBase.xaxis, title: horizontal ? "Registros" : "" },
        yaxis: { ...layoutBase.yaxis, title: "" }
    };

    Plotly.newPlot(id, datos, layout, {
        responsive: true,
        displaylogo: false
    });
}

async function cargarIndicadores() {
    const estado = document.getElementById("estadoCarga");
    const contenido = document.getElementById("contenidoIndicadores");
    estado.textContent = "Cargando indicadores...";
    estado.hidden = false;
    contenido.hidden = true;

    try {
        const campo = document.getElementById("campoFecha").value;
        const respuesta = await fetch(
            `/api/indicadores?fecha_campo=${encodeURIComponent(campo)}`
        );
        if (!respuesta.ok) throw new Error("No se pudieron consultar los indicadores.");

        const datos = await respuesta.json();
        const porcentaje = datos.total_registros
            ? datos.fechas_con_dato / datos.total_registros * 100
            : 0;

        document.getElementById("totalRegistros").textContent =
            formatoNumero(datos.total_registros);
        document.getElementById("fechasConDato").textContent =
            formatoNumero(datos.fechas_con_dato);
        document.getElementById("fechasSinDato").textContent =
            formatoNumero(datos.fechas_sin_dato);
        document.getElementById("porcentajeFechas").textContent =
            `${porcentaje.toLocaleString("es-PE", {maximumFractionDigits: 1})}% del total`;
        document.getElementById("campoConsultado").textContent =
            campo === "fecha_emision" ? "Fecha de emisión" : "Fecha de ingreso";

        const periodo = datos.fecha_minima && datos.fecha_maxima
            ? `${datos.fecha_minima} al ${datos.fecha_maxima}`
            : "Sin fechas disponibles";
        document.getElementById("periodoDisponible").textContent = periodo;

        dibujarBarras("graficoTipos", datos.tipos_documento);
        dibujarBarras("graficoDecisiones", datos.decisiones);
        dibujarBarras("graficoDepartamentos", datos.departamentos);

        Plotly.newPlot("graficoEvolucion", [{
            type: "scatter",
            mode: "lines+markers",
            x: datos.evolucion.map(x => x.periodo),
            y: datos.evolucion.map(x => x.total),
            hovertemplate: "%{x}<br>Registros: %{y:,}<extra></extra>"
        }], {
            ...layoutBase,
            margin: { l: 60, r: 20, t: 15, b: 55 },
            xaxis: { ...layoutBase.xaxis, title: "Año y mes" },
            yaxis: { ...layoutBase.yaxis, title: "Registros" }
        }, { responsive: true, displaylogo: false });

        estado.hidden = true;
        contenido.hidden = false;
    } catch (error) {
        console.error(error);
        estado.textContent = "No fue posible cargar los indicadores. Revise el servidor.";
    }
}

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("campoFecha").addEventListener("change", cargarIndicadores);
    cargarIndicadores();
});
'''
(js_dir / "indicadores.js").write_text(js, encoding="utf-8")
print("CREADO: dashboard/static/js/indicadores.js")

css = r'''.indicators-content {
    padding: 28px 34px;
}
.indicators-heading {
    display: flex;
    justify-content: space-between;
    align-items: end;
    gap: 20px;
    margin-bottom: 24px;
}
.indicators-heading h1 {
    margin: 8px 0;
    color: #142d4e;
    font-size: 27px;
}
.indicators-heading p {
    margin: 0;
    color: #667085;
}
.date-selector {
    display: grid;
    gap: 7px;
    min-width: 190px;
    color: #475467;
    font-size: 13px;
}
.date-selector select {
    padding: 10px 12px;
    border: 1px solid #d0d5dd;
    border-radius: 8px;
    background: white;
}
.coverage-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
    margin-bottom: 20px;
}
.coverage-card, .chart-panel {
    background: white;
    border: 1px solid #e7eaf0;
    border-radius: 12px;
    padding: 18px;
    min-width: 0;
}
.coverage-card span, .coverage-card small {
    display: block;
    color: #667085;
}
.coverage-card strong {
    display: block;
    margin: 10px 0 5px;
    color: #142d4e;
    font-size: 27px;
}
.coverage-card small {
    font-size: 12px;
}
.charts-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
}
.chart-panel h2 {
    margin: 0;
    color: #142d4e;
    font-size: 16px;
}
.chart-area {
    width: 100%;
    min-height: 330px;
}
.data-note {
    margin: 18px 0;
    color: #667085;
    font-size: 12px;
    line-height: 1.6;
}
.loading-indicators {
    padding: 35px;
    color: #667085;
    text-align: center;
}
.back-link {
    color: #245b91;
    text-decoration: none;
    font-size: 13px;
}
@media (max-width: 1000px) {
    .coverage-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 700px) {
    .indicators-content { padding: 20px 15px; }
    .indicators-heading { align-items: stretch; flex-direction: column; }
    .charts-grid { grid-template-columns: 1fr; }
    .coverage-grid { gap: 10px; }
    .coverage-card { padding: 13px; }
    .coverage-card strong { font-size: 22px; }
}
'''
(css_dir / "indicadores.css").write_text(css, encoding="utf-8")
print("CREADO: dashboard/static/css/indicadores.css")

plotly_js = js_dir / "plotly.min.js"
if not plotly_js.exists():
    plotly_js.write_text(plotly.offline.get_plotlyjs(), encoding="utf-8")
print("PLOTLY LOCAL:", plotly_js, f"({plotly_js.stat().st_size:,} bytes)")

print("\nINDICADORES INCORPORADOS.")
