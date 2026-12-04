
function llenarSelectFiltro(id, valores, textoInicial) {
    const select = document.getElementById(id);
    const actual = select.value;
    select.innerHTML =
        `<option value="">${textoInicial}</option>` +
        valores.map(valor =>
            `<option value="${escapar(valor)}">${escapar(valor)}</option>`
        ).join("");
    if (valores.includes(actual)) select.value = actual;
}

async function cargarCatalogosFiltros() {
    const departamento = document.getElementById("filtroDepartamento").value;
    const provincia = document.getElementById("filtroProvincia").value;
    const params = new URLSearchParams();
    if (departamento) params.set("departamento", departamento);
    if (provincia) params.set("provincia", provincia);

    const respuesta = await fetch(`/api/catalogos?${params}`);
    if (!respuesta.ok) throw new Error("No se pudieron cargar los catálogos");
    const datos = await respuesta.json();

    llenarSelectFiltro("filtroDepartamento", datos.departamentos || [], "Todos");
    llenarSelectFiltro("filtroProvincia", datos.provincias || [], "Todas");
    llenarSelectFiltro("filtroDistrito", datos.distritos || [], "Todos");
    llenarSelectFiltro("filtroTipo", datos.tipo_documento || [], "Todos");
    llenarSelectFiltro("filtroDecision", datos.decision_administrativa || [], "Todas");

    document.getElementById("filtroProvincia").disabled = !departamento;
    document.getElementById("filtroDistrito").disabled = !provincia;
}

function actualizarControlesFecha() {
    const periodo = document.getElementById("periodoFecha").value;
    document.getElementById("grupoAnio").hidden = !["anio", "mes"].includes(periodo);
    document.getElementById("grupoMes").hidden = periodo !== "mes";
    document.getElementById("grupoDesde").hidden = periodo !== "rango";
    document.getElementById("grupoHasta").hidden = periodo !== "rango";
}

function obtenerParametrosFiltros() {
    const params = new URLSearchParams();
    const filtros = [
        ["filtro_departamento", "filtroDepartamento"],
        ["filtro_provincia", "filtroProvincia"],
        ["filtro_distrito", "filtroDistrito"],
        ["tipo_documento", "filtroTipo"],
        ["decision", "filtroDecision"]
    ];

    for (const [clave, id] of filtros) {
        const valor = document.getElementById(id).value;
        if (valor) params.set(clave, valor);
    }

    const periodo = document.getElementById("periodoFecha").value;
    const anio = document.getElementById("fechaAnio").value.trim();
    const mes = document.getElementById("fechaMes").value;
    const desde = document.getElementById("fechaDesde").value;
    const hasta = document.getElementById("fechaHasta").value;

    const completo =
        (periodo === "anio" && /^\d{4}$/.test(anio)) ||
        (periodo === "mes" && /^\d{4}$/.test(anio) && !!mes) ||
        (periodo === "rango" && !!desde && !!hasta);

    if (completo) {
        params.set("fecha_campo", document.getElementById("fechaCampo").value);
        params.set("periodo", periodo);
        if (periodo === "anio" || periodo === "mes") params.set("anio", anio);
        if (periodo === "mes") params.set("mes", mes);
        if (periodo === "rango") {
            params.set("desde", desde);
            params.set("hasta", hasta);
        }
    }
    return params;
}

async function cargarDashboard() {
    const fecha = new Date();
    document.getElementById("fechaActual").textContent =
        fecha.toLocaleDateString("es-PE", {
            day: "2-digit", month: "long", year: "numeric"
        });

    try {
        const respuesta = await fetch(`/api/resumen?${obtenerParametrosFiltros()}`);
        if (!respuesta.ok) throw new Error("No se pudo consultar la base de datos");
        const datos = await respuesta.json();

        document.getElementById("totalRegistros").textContent =
            Number(datos.total_registros).toLocaleString("es-PE");
        document.getElementById("totalSolicitudes").textContent =
            Number(datos.solicitudes_unicas).toLocaleString("es-PE");
        document.getElementById("totalDocumentos").textContent =
            Number(datos.documentos).toLocaleString("es-PE");

        const departamentos = datos.departamentos || [];
        const maximo = Math.max(...departamentos.map(x => x.total), 1);
        document.getElementById("departamentos").innerHTML =
            departamentos.slice(0, 12).map(item => `
                <div class="rank-row">
                    <span class="rank-name">${escapar(item.departamento)}</span>
                    <span class="rank-number">${Number(item.total).toLocaleString("es-PE")}</span>
                    <div class="rank-track">
                        <div class="rank-fill" style="width:${item.total / maximo * 100}%"></div>
                    </div>
                </div>
            `).join("") || "<div class='loading'>Sin información territorial.</div>";

        document.getElementById("tiposDocumento").innerHTML =
            (datos.tipos_documento || []).map(item => `
                <div class="type-chip">
                    ${escapar(item.tipo_documento)}
                    <strong>${Number(item.total).toLocaleString("es-PE")}</strong>
                </div>
            `).join("") || "<div class='loading'>Sin documentos registrados.</div>";
    } catch (error) {
        console.error(error);
        document.getElementById("departamentos").innerHTML =
            `<div class='loading'>${escapar(error.message)}</div>`;
    }
}

function aplicarFiltrosDashboard() {
    mapaNivel = "departamento";
    mapaDepartamento = null;
    mapaProvincia = null;
    document.getElementById("mapDetail").hidden = true;
    cargarDashboard();
    if (mapaGeoJSON) cargarNivelMapa().catch(mostrarErrorMapa);
}

function escapar(valor) {
    return String(valor ?? "").replace(/[&<>"']/g, caracter => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[caracter]);
}

// --------------------------------------------------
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
    for (const [clave, valor] of obtenerParametrosFiltros()) parametros.set(clave, valor);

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

document.addEventListener("DOMContentLoaded", async () => {
    actualizarControlesFecha();
    try {
        await cargarCatalogosFiltros();
    } catch (error) {
        console.error(error);
    }

    cargarDashboard();
    cargarMapa();

    [
        "filtroTipo", "filtroDecision", "fechaCampo", "periodoFecha",
        "fechaAnio", "fechaMes", "fechaDesde", "fechaHasta"
    ].forEach(id => {
        document.getElementById(id).addEventListener("change", () => {
            if (id === "periodoFecha") actualizarControlesFecha();
            aplicarFiltrosDashboard();
        });
    });

    document.getElementById("filtroDepartamento").addEventListener("change", async () => {
        document.getElementById("filtroProvincia").value = "";
        document.getElementById("filtroDistrito").value = "";
        await cargarCatalogosFiltros();
        aplicarFiltrosDashboard();
    });

    document.getElementById("filtroProvincia").addEventListener("change", async () => {
        document.getElementById("filtroDistrito").value = "";
        await cargarCatalogosFiltros();
        aplicarFiltrosDashboard();
    });

    document.getElementById("filtroDistrito").addEventListener("change", aplicarFiltrosDashboard);

    document.getElementById("limpiarFiltros").addEventListener("click", async () => {
        [
            "filtroDepartamento", "filtroProvincia", "filtroDistrito",
            "filtroTipo", "filtroDecision", "fechaAnio", "fechaMes",
            "fechaDesde", "fechaHasta"
        ].forEach(id => document.getElementById(id).value = "");
        document.getElementById("fechaCampo").value = "fecha_emision";
        document.getElementById("periodoFecha").value = "";
        actualizarControlesFecha();
        await cargarCatalogosFiltros();
        aplicarFiltrosDashboard();
    });
});
