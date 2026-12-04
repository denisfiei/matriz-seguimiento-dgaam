const columnas = [
    ["numero", "N.º"],
    ["tipo_documento", "Tipo de documento"],
    ["numero_documento", "N.º de documento"],
    ["numero_resolucion_directoral", "N. de Resolución Directoral"],
    ["fecha_emision", "Fecha de emisión"],
    ["numero_informe", "N.º del informe"],
    ["fecha_informe", "Fecha del informe"],
    ["expediente", "N.º de expediente"],
    ["fecha_ingreso", "Fecha de ingreso"],
    ["solicitud_numero", "Solicitud N.º"],
    ["administrado", "Administrado"],
    ["ruc", "RUC"],
    ["instrumento_ambiental", "Instrumento ambiental"],
    ["actividad", "Actividad"],
    ["codigo_actividad", "Código de actividad"],
    ["distrito", "Distrito"],
    ["provincia", "Provincia"],
    ["departamento", "Departamento"],
    ["decision_administrativa", "Decisión administrativa"]
];

let paginaActual = 1;
const limite = 50;
let temporizadorBusqueda;

function escaparHTML(valor) {
    return String(valor ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#039;"
    })[c]);
}

function normalizarTipo(valor) {
    const limpio = String(valor ?? "").trim().replace(/\s+/g, " ");
    if (/^OF\s*-\s*DEAM$/i.test(limpio)) return "OF-DEAM";
    return limpio;
}

function prepararEncabezados() {
    document.getElementById("encabezados").innerHTML =
        columnas.map(c => `<th>${escaparHTML(c[1])}</th>`).join("");
}

function llenarSelect(id, valores, textoInicial) {
    const select = document.getElementById(id);
    const valorActual = select.value;

    select.innerHTML =
        `<option value="">${textoInicial}</option>` +
        valores.map(valor =>
            `<option value="${escaparHTML(valor)}">${escaparHTML(valor)}</option>`
        ).join("");

    if (valores.includes(valorActual)) select.value = valorActual;
}

async function cargarCatalogos() {
    const departamento = document.getElementById("filtroDepartamento").value;
    const provincia = document.getElementById("filtroProvincia").value;

    const parametros = new URLSearchParams();
    if (departamento) parametros.set("departamento", departamento);
    if (provincia) parametros.set("provincia", provincia);

    const respuesta = await fetch(`/api/catalogos?${parametros}`);
    if (!respuesta.ok) throw new Error("No se pudieron cargar los catálogos");

    const datos = await respuesta.json();

    llenarSelect("filtroDepartamento", datos.departamentos || [], "Todos");
    llenarSelect("filtroProvincia", datos.provincias || [], "Todas");
    llenarSelect("filtroDistrito", datos.distritos || [], "Todos");
    llenarSelect(
        "filtroTipo",
        (datos.tipo_documento || []).map(normalizarTipo)
            .filter((valor, indice, lista) => lista.indexOf(valor) === indice)
            .sort(),
        "Todos"
    );
    llenarSelect(
        "filtroDecision",
        datos.decision_administrativa || [],
        "Todas"
    );

    document.getElementById("filtroProvincia").disabled = !departamento;
    document.getElementById("filtroDistrito").disabled = !provincia;
}

function actualizarControlesFecha() {
    const periodo = document.getElementById("periodoFecha").value;

    document.getElementById("grupoAnio").hidden =
        !["anio", "mes"].includes(periodo);
    document.getElementById("grupoMes").hidden = periodo !== "mes";
    document.getElementById("grupoDesde").hidden = periodo !== "rango";
    document.getElementById("grupoHasta").hidden = periodo !== "rango";
}

function obtenerParametros() {
    const parametros = new URLSearchParams({
        pagina: paginaActual,
        limite
    });

    const busquedas = [
        ["buscar_solicitud", "buscarSolicitud"],
        ["buscar_documento", "buscarDocumento"],
        ["buscar_expediente", "buscarExpediente"],
        ["buscar_administrado", "buscarAdministrado"],
        ["buscar_ruc", "buscarRuc"]
    ];

    for (const [clave, id] of busquedas) {
        const valor = document.getElementById(id).value.trim();
        if (valor) parametros.set(clave, valor);
    }

    const filtros = [
        ["departamento", "filtroDepartamento"],
        ["provincia", "filtroProvincia"],
        ["distrito", "filtroDistrito"],
        ["tipo_documento", "filtroTipo"],
        ["decision", "filtroDecision"]
    ];

    for (const [clave, id] of filtros) {
        const valor = document.getElementById(id).value;
        if (valor) parametros.set(clave, valor);
    }

    const periodo = document.getElementById("periodoFecha").value;

    if (periodo) {
        const campo = document.getElementById("fechaCampo").value;
        parametros.set("fecha_campo", campo);
        parametros.set("periodo", periodo);

        if (periodo === "anio" || periodo === "mes") {
            const anio = document.getElementById("fechaAnio").value.trim();
            if (anio) parametros.set("anio", anio);

            if (periodo === "mes") {
                const mes = document.getElementById("fechaMes").value;
                if (mes) parametros.set("mes", mes);
            }
        }

        if (periodo === "rango") {
            const desde = document.getElementById("fechaDesde").value;
            const hasta = document.getElementById("fechaHasta").value;
            if (desde) parametros.set("desde", desde);
            if (hasta) parametros.set("hasta", hasta);
        }
    }

    return parametros;
}

async function cargarRegistros() {
    const filas = document.getElementById("filas");
    filas.innerHTML =
        `<tr><td class="empty" colspan="${columnas.length}">Consultando registros...</td></tr>`;

    try {
        const parametros = obtenerParametros();
        const respuesta = await fetch(`/api/registros?${parametros}`);

        const datos = await respuesta.json();
        if (!respuesta.ok) {
            throw new Error(datos.error || "Error en la consulta");
        }

        document.getElementById("resultadoTexto").textContent =
            `${Number(datos.total).toLocaleString("es-PE")} registros encontrados`;

        const inicio = datos.total === 0 ? 0 : (paginaActual - 1) * limite + 1;
        const fin = Math.min(paginaActual * limite, datos.total);

        document.getElementById("paginaTexto").textContent =
            `Mostrando ${inicio}–${fin} de ${Number(datos.total).toLocaleString("es-PE")}`;

        document.getElementById("anterior").disabled = paginaActual <= 1;
        document.getElementById("siguiente").disabled = fin >= datos.total;

        if (!datos.registros.length) {
            filas.innerHTML =
                `<tr><td class="empty" colspan="${columnas.length}">No se encontraron registros.</td></tr>`;
            return;
        }

        filas.innerHTML = datos.registros.map((registro, indice) => `
            <tr>${columnas.map(([campo]) => {
                let valor = campo === "numero"
                    ? inicio + indice
                    : (registro[campo] ?? "");
                if (campo === "tipo_documento") valor = normalizarTipo(valor);
                return `<td title="${escaparHTML(valor)}">${escaparHTML(valor)}</td>`;
            }).join("")}</tr>
        `).join("");

    } catch (error) {
        console.error(error);
        filas.innerHTML =
            `<tr><td class="empty" colspan="${columnas.length}">${escaparHTML(error.message)}</td></tr>`;
    }
}

function aplicarFiltros() {
    paginaActual = 1;
    cargarRegistros();
}

document.addEventListener("DOMContentLoaded", async () => {
    prepararEncabezados();
    actualizarControlesFecha();

    try {
        await cargarCatalogos();
    } catch (error) {
        console.error(error);
    }

    cargarRegistros();

    const idsFiltros = [
        "filtroTipo", "filtroDecision",
        "fechaCampo", "periodoFecha", "fechaAnio",
        "fechaMes", "fechaDesde", "fechaHasta"
    ];

    idsFiltros.forEach(id => {
        document.getElementById(id).addEventListener("change", () => {
            if (id === "periodoFecha") actualizarControlesFecha();
            aplicarFiltros();
        });
    });

    document.getElementById("filtroDepartamento").addEventListener("change", async () => {
        document.getElementById("filtroProvincia").value = "";
        document.getElementById("filtroDistrito").value = "";
        await cargarCatalogos();
        aplicarFiltros();
    });

    document.getElementById("filtroProvincia").addEventListener("change", async () => {
        document.getElementById("filtroDistrito").value = "";
        await cargarCatalogos();
        aplicarFiltros();
    });

    document.getElementById("filtroDistrito").addEventListener("change", aplicarFiltros);

    [
        "buscarSolicitud",
        "buscarDocumento",
        "buscarExpediente",
        "buscarAdministrado",
        "buscarRuc"
    ].forEach(id => {
        document.getElementById(id).addEventListener("input", () => {
            clearTimeout(temporizadorBusqueda);
            temporizadorBusqueda = setTimeout(aplicarFiltros, 350);
        });
    });

    document.getElementById("anterior").addEventListener("click", () => {
        if (paginaActual > 1) {
            paginaActual--;
            cargarRegistros();
        }
    });

    document.getElementById("siguiente").addEventListener("click", () => {
        paginaActual++;
        cargarRegistros();
    });

    document.getElementById("limpiarFiltros").addEventListener("click", async () => {
        [
            "filtroDepartamento", "filtroProvincia", "filtroDistrito",
            "filtroTipo", "filtroDecision", "fechaAnio", "fechaMes",
            "fechaDesde", "fechaHasta",
    "buscarSolicitud", "buscarDocumento", "buscarExpediente",
    "buscarAdministrado", "buscarRuc"
        ].forEach(id => document.getElementById(id).value = "");

        document.getElementById("fechaCampo").value = "fecha_emision";
        document.getElementById("periodoFecha").value = "";
        actualizarControlesFecha();

        await cargarCatalogos();
        aplicarFiltros();
    });
});


async function exportarExcel() {
    const boton = document.getElementById("exportarExcel");
    const textoOriginal = boton.textContent;

    try {
        const parametros = obtenerParametros();
        parametros.delete("pagina");
        parametros.delete("limite");
        parametros.set("formato", "excel");

        boton.disabled = true;
        boton.textContent = "Preparando Excel...";

        const respuesta = await fetch(`/api/registros?${parametros}`);

        if (!respuesta.ok) {
            let mensaje = "No se pudo generar el Excel";
            try {
                const error = await respuesta.json();
                mensaje = error.error || mensaje;
            } catch (_) {}
            throw new Error(mensaje);
        }

        const archivo = await respuesta.blob();
        const url = URL.createObjectURL(archivo);
        const enlace = document.createElement("a");

        enlace.href = url;
        enlace.download = "matriz_dgaam.xlsx";
        document.body.appendChild(enlace);
        enlace.click();
        enlace.remove();

        setTimeout(() => URL.revokeObjectURL(url), 1000);

    } catch (error) {
        alert(error.message || "Error al exportar los registros");
        console.error(error);
    } finally {
        boton.disabled = false;
        boton.textContent = textoOriginal;
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const boton = document.getElementById("exportarExcel");
    if (boton) {
        boton.addEventListener("click", exportarExcel);
    }
});
