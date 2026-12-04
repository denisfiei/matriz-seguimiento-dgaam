const formatoNumero = valor =>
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


function escaparIndicador(valor) {
    return String(valor ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#039;"
    })[c]);
}

function llenarSelectIndicador(id, valores, textoInicial) {
    const select = document.getElementById(id);
    const actual = select.value;
    select.innerHTML =
        `<option value="">${textoInicial}</option>` +
        valores.map(valor =>
            `<option value="${escaparIndicador(valor)}">${escaparIndicador(valor)}</option>`
        ).join("");
    if (valores.includes(actual)) select.value = actual;
}

async function cargarCatalogosIndicadores() {
    const departamento = document.getElementById("filtroDepartamento").value;
    const provincia = document.getElementById("filtroProvincia").value;
    const params = new URLSearchParams();
    if (departamento) params.set("departamento", departamento);
    if (provincia) params.set("provincia", provincia);

    const respuesta = await fetch(`/api/catalogos?${params}`);
    if (!respuesta.ok) throw new Error("No se pudieron cargar los catálogos");
    const datos = await respuesta.json();

    llenarSelectIndicador("filtroDepartamento", datos.departamentos || [], "Todos");
    llenarSelectIndicador("filtroProvincia", datos.provincias || [], "Todas");
    llenarSelectIndicador("filtroDistrito", datos.distritos || [], "Todos");
    llenarSelectIndicador("filtroTipo", datos.tipo_documento || [], "Todos");
    llenarSelectIndicador("filtroDecision", datos.decision_administrativa || [], "Todas");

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

function obtenerParametrosIndicadores() {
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
        params.set("periodo", periodo);
        params.set("anio", anio);
        if (periodo === "mes") params.set("mes", mes);
        if (periodo === "rango") {
            params.set("desde", desde);
            params.set("hasta", hasta);
        }
    }

    params.set("fecha_campo", document.getElementById("fechaCampo").value);
    return params;
}

async function cargarIndicadores() {
    const estado = document.getElementById("estadoCarga");
    const contenido = document.getElementById("contenidoIndicadores");
    estado.textContent = "Cargando indicadores...";
    estado.hidden = false;
    contenido.hidden = true;

    try {
        const campo = document.getElementById("fechaCampo").value;
        const params = obtenerParametrosIndicadores();
        const respuesta = await fetch(`/api/indicadores?${params}`);
        if (!respuesta.ok) {
            const error = await respuesta.json();
            throw new Error(error.error || "No se pudieron consultar los indicadores.");
        }

        const datos = await respuesta.json();
        const porcentaje = datos.total_registros
            ? datos.fechas_con_dato / datos.total_registros * 100 : 0;

        document.getElementById("totalRegistros").textContent = formatoNumero(datos.total_registros);
        document.getElementById("fechasConDato").textContent = formatoNumero(datos.fechas_con_dato);
        document.getElementById("fechasSinDato").textContent = formatoNumero(datos.fechas_sin_dato);
        document.getElementById("porcentajeFechas").textContent =
            `${porcentaje.toLocaleString("es-PE", {maximumFractionDigits: 1})}% del total`;

        const etiquetas = {
            fecha_emision: "Fecha de emisión",
            fecha_ingreso: "Fecha de ingreso",
            fecha_informe: "Fecha del informe"
        };
        document.getElementById("campoConsultado").textContent = etiquetas[campo] || campo;

        document.getElementById("periodoDisponible").textContent =
            datos.fecha_minima && datos.fecha_maxima
                ? `${datos.fecha_minima} al ${datos.fecha_maxima}`
                : "Sin fechas disponibles";

        dibujarBarras("graficoTipos", datos.tipos_documento || []);
        dibujarBarras("graficoDecisiones", datos.decisiones || []);
        dibujarBarras("graficoDepartamentos", datos.departamentos || []);

        Plotly.newPlot("graficoEvolucion", [{
            type: "scatter",
            mode: "lines+markers",
            x: (datos.evolucion || []).map(x => x.periodo),
            y: (datos.evolucion || []).map(x => x.total),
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
        estado.textContent = error.message || "No fue posible cargar los indicadores.";
        estado.hidden = false;
    }
}

document.addEventListener("DOMContentLoaded", async () => {
    actualizarControlesFecha();
    try {
        await cargarCatalogosIndicadores();
    } catch (error) {
        console.error(error);
    }

    cargarIndicadores();

    [
        "filtroTipo", "filtroDecision", "fechaCampo", "periodoFecha",
        "fechaAnio", "fechaMes", "fechaDesde", "fechaHasta"
    ].forEach(id => {
        document.getElementById(id).addEventListener("change", () => {
            if (id === "periodoFecha") actualizarControlesFecha();
            cargarIndicadores();
        });
    });

    document.getElementById("filtroDepartamento").addEventListener("change", async () => {
        document.getElementById("filtroProvincia").value = "";
        document.getElementById("filtroDistrito").value = "";
        await cargarCatalogosIndicadores();
        cargarIndicadores();
    });

    document.getElementById("filtroProvincia").addEventListener("change", async () => {
        document.getElementById("filtroDistrito").value = "";
        await cargarCatalogosIndicadores();
        cargarIndicadores();
    });

    document.getElementById("filtroDistrito").addEventListener("change", cargarIndicadores);

    document.getElementById("limpiarFiltros").addEventListener("click", async () => {
        [
            "filtroDepartamento", "filtroProvincia", "filtroDistrito",
            "filtroTipo", "filtroDecision", "fechaAnio", "fechaMes",
            "fechaDesde", "fechaHasta"
        ].forEach(id => document.getElementById(id).value = "");
        document.getElementById("fechaCampo").value = "fecha_emision";
        document.getElementById("periodoFecha").value = "";
        actualizarControlesFecha();
        await cargarCatalogosIndicadores();
        cargarIndicadores();
    });
});
