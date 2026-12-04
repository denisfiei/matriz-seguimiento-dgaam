
from pathlib import Path
from datetime import datetime
import re

BASE = Path(__file__).resolve().parent.parent
marca = datetime.now().strftime("%Y%m%d_%H%M%S")

archivos = [
    BASE / "app.py",
    BASE / "dashboard/templates/index.html",
    BASE / "dashboard/static/js/dashboard.js",
    BASE / "dashboard/static/css/app.css",
]

for archivo in archivos:
    if not archivo.exists():
        raise SystemExit(f"FALTA ARCHIVO: {archivo}")


def reemplazar(texto, anterior, nuevo, nombre):
    cantidad = texto.count(anterior)
    if cantidad != 1:
        raise SystemExit(
            f"ERROR en {nombre}: se esperaba una coincidencia "
            f"y hay {cantidad}"
        )
    return texto.replace(anterior, nuevo, 1)


# --------------------------------------------------
# 1. BACKUPS
# --------------------------------------------------
for archivo in archivos:
    respaldo = archivo.with_name(
        f"{archivo.stem}_antes_mapa_{marca}{archivo.suffix}"
    )
    respaldo.write_bytes(archivo.read_bytes())
    print("Respaldo:", respaldo.relative_to(BASE))


# --------------------------------------------------
# 2. API TERRITORIAL
# --------------------------------------------------
app_path = BASE / "app.py"
app = app_path.read_text(encoding="utf-8")

app = reemplazar(
    app,
    'SELECT departamento, provincia, distrito\n            FROM registros',
    'SELECT departamento, provincia, distrito, tipo_documento\n            FROM registros',
    "consulta territorial"
)

app = reemplazar(
    app,
    '''            "nombre": territorio["distrito"],
            "total": 0
        })
        distritos[codigo]["total"] += 1''',
    '''            "nombre": territorio["distrito"],
            "total": 0,
            "tipos_documento": {}
        })
        distritos[codigo]["total"] += 1

        tipo = str(fila["tipo_documento"] or "").strip()
        if tipo:
            tipo_clave = (
                "OF-DEAM"
                if tipo.upper().replace(" ", "") == "OF-DEAM"
                else tipo
            )
            tipos = distritos[codigo]["tipos_documento"]
            tipos[tipo_clave] = tipos.get(tipo_clave, 0) + 1''',
    "agregación de documentos por distrito"
)

app = reemplazar(
    app,
    '''    if nivel == "departamento":
        items = datos["departamentos"]

    elif nivel == "provincia":
        if not departamento:
            return jsonify({"error": "Debe indicar el UBIGEO del departamento"}), 400
        items = [
            x for x in datos["provincias"]
            if x["departamento_ubigeo"] == departamento
        ]

    else:
        if not provincia:
            return jsonify({"error": "Debe indicar el UBIGEO de la provincia"}), 400
        items = [
            x for x in datos["distritos"]
            if x["provincia_ubigeo"] == provincia
        ]

    return jsonify({
        "nivel": nivel,
        "elementos": items,''',
    '''    if nivel == "departamento":
        items = datos["departamentos"]
        distritos_mapa = datos["distritos"]

    elif nivel == "provincia":
        if not departamento:
            return jsonify({"error": "Debe indicar el UBIGEO del departamento"}), 400
        items = [
            x for x in datos["provincias"]
            if x["departamento_ubigeo"] == departamento
        ]
        distritos_mapa = [
            x for x in datos["distritos"]
            if x["departamento_ubigeo"] == departamento
        ]

    else:
        if not provincia:
            return jsonify({"error": "Debe indicar el UBIGEO de la provincia"}), 400
        items = [
            x for x in datos["distritos"]
            if x["provincia_ubigeo"] == provincia
        ]
        distritos_mapa = items

    return jsonify({
        "nivel": nivel,
        "elementos": items,
        "distritos": distritos_mapa,''',
    "respuesta API del mapa"
)

app_path.write_text(app, encoding="utf-8")


# --------------------------------------------------
# 3. HTML
# --------------------------------------------------
html_path = BASE / "dashboard/templates/index.html"
html = html_path.read_text(encoding="utf-8")

anterior_html = '''                    <div class="map-placeholder">
                        <div class="map-symbol">⌖</div>
                        <strong>Mapa interactivo del Perú</strong>
                        <p>Se incorporarán las capas oficiales de departamentos, provincias y distritos.</p>
                    </div>'''

nuevo_html = '''                    <div class="map-toolbar">
                        <div id="mapBreadcrumb" class="map-breadcrumb">
                            <button type="button" data-map-level="departamento">Perú</button>
                        </div>
                        <button id="mapBack" class="map-back" type="button" disabled>
                            ← Volver
                        </button>
                    </div>

                    <div id="mapSummary" class="map-summary">
                        Cargando información territorial...
                    </div>

                    <div id="mapaPeru" class="map-canvas">
                        <div class="loading">Cargando mapa del Perú...</div>
                    </div>

                    <div id="mapDetail" class="map-detail" hidden></div>

                    <div class="map-legend">
                        <span class="legend-gradient"></span>
                        <span>Menos registros</span>
                        <span>Más registros</span>
                    </div>

                    <p class="map-note">
                        Cartografía de referencia para análisis estadístico.
                        Algunas geometrías presentan advertencias o son aproximadas;
                        no deben utilizarse para determinar límites legales.
                    </p>

                    <div id="mapStatus" class="map-status" role="status"></div>'''

html = reemplazar(
    html,
    anterior_html,
    nuevo_html,
    "HTML del mapa"
)

html = reemplazar(
    html,
    '<script src="{{ url_for(\'static\', filename=\'js/dashboard.js\') }}"></script>',
    '''<script src="{{ url_for('static', filename='js/plotly.min.js') }}"></script>
<script src="{{ url_for('static', filename='js/dashboard.js') }}"></script>''',
    "carga de Plotly"
)

html_path.write_text(html, encoding="utf-8")


# --------------------------------------------------
# 4. CSS
# --------------------------------------------------
css_path = BASE / "dashboard/static/css/app.css"
css = css_path.read_text(encoding="utf-8")

patron_css = re.compile(
    r'\.map-placeholder\s*\{.*?\.map-placeholder p\s*\{.*?\}\s*',
    re.DOTALL
)

nuevo_css = '''
.map-toolbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    margin-top: 17px;
    flex-wrap: wrap;
}

.map-breadcrumb {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
}

.map-breadcrumb button {
    border: 0;
    background: transparent;
    color: #2867a8;
    cursor: pointer;
    font-size: 11px;
    font-weight: 650;
    padding: 4px 2px;
}

.map-breadcrumb button:not(:last-child)::after {
    content: " /";
    color: #9aa7b5;
    margin-left: 7px;
}

.map-breadcrumb button:last-child {
    color: #344d67;
    cursor: default;
}

.map-back {
    border: 1px solid var(--border);
    border-radius: 5px;
    background: #fff;
    color: #50677e;
    padding: 7px 10px;
    font-size: 10px;
    cursor: pointer;
}

.map-back:disabled {
    opacity: .4;
    cursor: default;
}

.map-summary {
    color: #617287;
    font-size: 11px;
    margin: 12px 0 3px;
}

.map-canvas {
    width: 100%;
    min-height: 390px;
    margin-top: 5px;
    overflow: hidden;
}

.map-canvas .loading {
    padding: 100px 10px;
    text-align: center;
}

.map-detail {
    border: 1px solid var(--border);
    border-radius: 7px;
    background: #f8fafc;
    padding: 13px 15px;
    margin-top: 8px;
}

.map-detail h4 {
    color: var(--navy);
    font-size: 12px;
    margin: 0 0 7px;
}

.map-detail-total {
    color: #2867a8;
    font-size: 23px;
    font-weight: 700;
    margin-bottom: 10px;
}

.map-detail-list {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
}

.map-detail-item {
    background: #fff;
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 7px 9px;
    color: #53677d;
    font-size: 10px;
}

.map-detail-item strong {
    color: var(--navy);
    margin-left: 5px;
}

.map-legend {
    display: flex;
    align-items: center;
    gap: 8px;
    color: #8290a1;
    font-size: 9px;
    margin-top: 5px;
}

.legend-gradient {
    display: inline-block;
    width: 75px;
    height: 8px;
    border-radius: 5px;
    background: linear-gradient(90deg, #eff6fc, #2867a8);
}

.map-note {
    color: #8996a5;
    font-size: 9px;
    line-height: 1.5;
    margin: 12px 0 0;
}

.map-status {
    color: #9b6b36;
    font-size: 10px;
    margin-top: 7px;
}

@media (max-width: 700px) {
    .map-canvas { min-height: 300px; }
}
'''

coincidencias = list(patron_css.finditer(css))

if len(coincidencias) != 1:
    raise SystemExit(
        "ERROR CSS: se esperaba un bloque provisional "
        f"y se encontraron {len(coincidencias)}"
    )

css = patron_css.sub(nuevo_css, css, count=1)
css_path.write_text(css, encoding="utf-8")


# --------------------------------------------------
# 5. JAVASCRIPT
# --------------------------------------------------
js_path = BASE / "dashboard/static/js/dashboard.js"
js = js_path.read_text(encoding="utf-8")

js = reemplazar(
    js,
    'document.addEventListener("DOMContentLoaded", cargarDashboard);',
    '''// --------------------------------------------------
// MAPA INTERACTIVO DEL PERÚ
// --------------------------------------------------
let mapaGeoJSON = null;
let mapaNivel = "departamento";
let mapaDepartamento = null;
let mapaProvincia = null;
let mapaPlotCreado = false;
let mapaEventoRegistrado = false;

async function cargarMapa() {
    const contenedor = document.getElementById("mapaPeru");

    try {
        if (typeof Plotly === "undefined") {
            throw new Error("No se pudo cargar Plotly.");
        }

        const respuestaGeo = await fetch("/static/geo/distritos.geojson");
        if (!respuestaGeo.ok) {
            throw new Error("No se pudo cargar la cartografía.");
        }

        mapaGeoJSON = await respuestaGeo.json();

        document.getElementById("mapBreadcrumb").addEventListener("click", evento => {
            const boton = evento.target.closest("[data-map-level]");
            if (!boton) return;

            const nivel = boton.dataset.mapLevel;

            if (nivel === "departamento") {
                mapaNivel = "departamento";
                mapaDepartamento = null;
                mapaProvincia = null;
            } else if (nivel === "provincia" && mapaDepartamento) {
                mapaNivel = "provincia";
                mapaProvincia = null;
            } else if (nivel === "distrito" && mapaProvincia) {
                mapaNivel = "provincia";
                mapaProvincia = null;
            }

            cargarNivelMapa().catch(mostrarErrorMapa);
        });

        document.getElementById("mapBack").addEventListener("click", () => {
            if (mapaNivel === "distrito") {
                mapaNivel = "provincia";
                mapaProvincia = null;
            } else if (mapaNivel === "provincia") {
                mapaNivel = "departamento";
                mapaDepartamento = null;
            }

            cargarNivelMapa().catch(mostrarErrorMapa);
        });

        await cargarNivelMapa();

    } catch (error) {
        console.error("Error del mapa:", error);

        contenedor.innerHTML =
            "<div class='loading'>No fue posible cargar el mapa territorial.</div>";

        document.getElementById("mapStatus").textContent = error.message;
    }
}

async function cargarNivelMapa() {
    const parametros = new URLSearchParams({ nivel: mapaNivel });

    if (mapaDepartamento) {
        parametros.set("departamento", mapaDepartamento);
    }

    if (mapaProvincia) {
        parametros.set("provincia", mapaProvincia);
    }

    const respuesta = await fetch("/api/mapa?" + parametros.toString());

    if (!respuesta.ok) {
        throw new Error("No se pudieron consultar los datos del mapa.");
    }

    const datos = await respuesta.json();

    await dibujarMapa(datos);
    actualizarRutaMapa(datos);
}

async function dibujarMapa(datos) {
    const contenedor = document.getElementById("mapaPeru");

    const departamentos = new Map(
        datos.elementos.map(x => [x.ubigeo, x])
    );

    const provincias = new Map(
        datos.elementos.map(x => [x.ubigeo, x])
    );

    const distritos = new Map(
        (datos.distritos || []).map(x => [x.ubigeo, x])
    );

    const codigosValidos = new Set(
        (datos.distritos || []).map(x => String(x.ubigeo))
    );

    let features = mapaGeoJSON.features.filter(
        f => codigosValidos.has(String(f.properties.ubigeo))
    );

    if (mapaNivel === "provincia") {
        features = features.filter(f =>
            f.properties.ubigeo_departamento === mapaDepartamento
        );
    } else if (mapaNivel === "distrito") {
        features = features.filter(f =>
            f.properties.ubigeo_provincia === mapaProvincia
        );
    }

    const geojson = {
        type: "FeatureCollection",
        features
    };

    const locations = [];
    const valores = [];
    const customdata = [];

    for (const feature of features) {
        const p = feature.properties;

        let item;
        let id;
        let nombre;

        if (mapaNivel === "departamento") {
            id = p.ubigeo_departamento;
            item = departamentos.get(id);
            nombre = item?.nombre || p.nombre_departamento;

        } else if (mapaNivel === "provincia") {
            id = p.ubigeo_provincia;
            item = provincias.get(id);
            nombre = item?.nombre || p.nombre_provincia;

        } else {
            id = p.ubigeo;
            item = distritos.get(id);
            nombre = item?.nombre || p.nombre;
        }

        locations.push(p.ubigeo);
        valores.push(item?.total || 0);
        customdata.push([id, nombre, item?.total || 0]);
    }

    const maximo = Math.max(1, ...valores);

    const traza = {
        type: "choropleth",
        geojson,
        featureidkey: "properties.ubigeo",
        locations,
        z: valores,
        customdata,
        zmin: 0,
        zmax: maximo,

        colorscale: [
            [0, "#eff6fc"],
            [0.25, "#c9dff1"],
            [0.5, "#8db8dc"],
            [0.75, "#528cbd"],
            [1, "#205b91"]
        ],

        marker: {
            line: {
                color: "#ffffff",
                width: 0.35
            }
        },

        hovertemplate:
            "<b>%{customdata[1]}</b><br>" +
            "Registros: %{customdata[2]:,}<extra></extra>"
    };

    const layout = {
        autosize: true,
        margin: {
            t: 5,
            r: 5,
            b: 5,
            l: 5
        },
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        showlegend: false,

        geo: {
            fitbounds: "locations",
            projection: {
                type: "mercator"
            },
            showcoastlines: false,
            showcountries: true,
            showland: true,
            showframe: false,
            bgcolor: "rgba(0,0,0,0)"
        }
    };

    const config = {
        responsive: true,
        displayModeBar: false,
        scrollZoom: false
    };

    if (!mapaPlotCreado) {
        await Plotly.newPlot(contenedor, [traza], layout, config);
        mapaPlotCreado = true;

    } else {
        await Plotly.react(contenedor, [traza], layout, config);
    }

    if (!mapaEventoRegistrado) {
        contenedor.on("plotly_click", evento => {
            const punto = evento.points?.[0];

            if (!punto || !punto.customdata) return;

            const [id, nombre, total] = punto.customdata;

            if (mapaNivel === "departamento") {
                mapaDepartamento = id;
                mapaProvincia = null;
                mapaNivel = "provincia";

                cargarNivelMapa()
                    .then(() => mostrarDetalleTerritorio(
                        id, nombre, total, datos.distritos || [], "departamento"
                    ))
                    .catch(mostrarErrorMapa);

            } else if (mapaNivel === "provincia") {
                mapaProvincia = id;
                mapaNivel = "distrito";

                cargarNivelMapa()
                    .then(() => mostrarDetalleTerritorio(
                        id, nombre, total, datos.distritos || [], "provincia"
                    ))
                    .catch(mostrarErrorMapa);

            } else {
                mostrarDetalleDistrito(
                    id,
                    nombre,
                    total,
                    datos.distritos || []
                );
            }
        });

        mapaEventoRegistrado = true;
    }

    const suma = datos.elementos.reduce(
        (acumulado, x) => acumulado + Number(x.total || 0),
        0
    );

    const etiqueta = {
        departamento: "departamentos",
        provincia: "provincias",
        distrito: "distritos"
    }[mapaNivel];

    document.getElementById("mapSummary").textContent =
        `${datos.elementos.length} ${etiqueta} · ` +
        `${suma.toLocaleString("es-PE")} registros en el nivel seleccionado`;

    document.getElementById("mapStatus").textContent =
        `${Number(datos.total_vinculado).toLocaleString("es-PE")} registros vinculados ` +
        `· ${Number(datos.sin_ubicacion).toLocaleString("es-PE")} sin ubicación completa`;
}

function actualizarRutaMapa(datos) {
    const ruta = document.getElementById("mapBreadcrumb");

    let html =
        '<button type="button" data-map-level="departamento">Perú</button>';

    if (mapaDepartamento) {
        const dept = mapaGeoJSON.features.find(
            f => f.properties.ubigeo_departamento === mapaDepartamento
        )?.properties.nombre_departamento || mapaDepartamento;

        html +=
            `<button type="button" data-map-level="provincia">${escapar(dept)}</button>`;
    }

    if (mapaProvincia) {
        const prov = mapaGeoJSON.features.find(
            f => f.properties.ubigeo_provincia === mapaProvincia
        )?.properties.nombre_provincia || mapaProvincia;

        html +=
            `<button type="button" data-map-level="distrito">${escapar(prov)}</button>`;
    }

    ruta.innerHTML = html;

    document.getElementById("mapBack").disabled =
        mapaNivel === "departamento";

    document.getElementById("mapDetail").hidden = true;
}

function mostrarDetalleDistrito(id, nombre, total, distritos) {
    const item = distritos.find(x => x.ubigeo === id);
    const tipos = item?.tipos_documento || {};

    const lista = Object.entries(tipos)
        .sort((a, b) => b[1] - a[1])
        .map(([tipo, cantidad]) => `
            <div class="map-detail-item">
                ${escapar(tipo)}
                <strong>${Number(cantidad).toLocaleString("es-PE")}</strong>
            </div>
        `)
        .join("");

    const detalle = document.getElementById("mapDetail");

    detalle.innerHTML = `
        <h4>${escapar(nombre)} · ${escapar(id)}</h4>

        <div class="map-detail-total">
            ${Number(total).toLocaleString("es-PE")} registros
        </div>

        <div class="map-detail-list">
            ${lista || "<span class='loading'>Sin distribución documental disponible.</span>"}
        </div>
    `;

    detalle.hidden = false;
}

function mostrarDetalleTerritorio(id, nombre, total, distritos, nivel) {
    const miembros = distritos.filter(d => {
        const codigo = nivel === "departamento"
            ? d.departamento_ubigeo
            : d.provincia_ubigeo;

        return String(codigo) === String(id);
    });

    const tipos = {};

    for (const distrito of miembros) {
        for (const [tipo, cantidad] of Object.entries(
            distrito.tipos_documento || {}
        )) {
            tipos[tipo] = (tipos[tipo] || 0) + Number(cantidad || 0);
        }
    }

    const lista = Object.entries(tipos)
        .sort((a, b) => b[1] - a[1])
        .map(([tipo, cantidad]) => `
            <div class="map-detail-item">
                ${escapar(tipo)}
                <strong>${Number(cantidad).toLocaleString("es-PE")}</strong>
            </div>
        `)
        .join("");

    const detalle = document.getElementById("mapDetail");

    detalle.innerHTML = `
        <h4>${escapar(nombre)} · ${escapar(id)}</h4>

        <div class="map-detail-total">
            ${Number(total).toLocaleString("es-PE")} registros
        </div>

        <div class="map-detail-list">
            ${lista || "<span class='loading'>Sin distribución documental disponible.</span>"}
        </div>
    `;

    detalle.hidden = false;
}

function mostrarErrorMapa(error) {
    console.error(error);

    document.getElementById("mapStatus").textContent =
        "Error al actualizar el mapa: " + error.message;
}

document.addEventListener("DOMContentLoaded", () => {
    cargarDashboard();
    cargarMapa();
});''',
    "inicialización del dashboard"
)

js_path.write_text(js, encoding="utf-8")


# --------------------------------------------------
# 6. FINAL
# --------------------------------------------------
print()
print("ACTUALIZACIÓN DEL MAPA INTERACTIVO COMPLETADA")
print("Archivos modificados: app.py, index.html, dashboard.js y app.css")
print("Base de datos: SIN MODIFICACIONES")
