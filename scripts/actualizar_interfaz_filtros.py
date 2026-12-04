from pathlib import Path

base = Path(".")
html = base / "dashboard/templates/registros.html"
js = base / "dashboard/static/js/registros.js"
css = base / "dashboard/static/css/registros.css"

for archivo in (html, js, css):
    if not archivo.exists():
        raise SystemExit(f"No existe el archivo: {archivo}")

# Copias de seguridad
for archivo in (html, js, css):
    copia = archivo.with_name(
        archivo.stem + "_antes_filtros" + archivo.suffix
    )
    copia.write_bytes(archivo.read_bytes())
    print("COPIA:", copia)

contenido = html.read_text(encoding="utf-8")

marcador = '                <div class="table-wrap">'
if marcador not in contenido:
    raise SystemExit("No se encontró el lugar para insertar los filtros.")

if 'id="filtroDepartamento"' in contenido:
    raise SystemExit("Los filtros ya parecen estar insertados. No se modificó HTML.")

bloque = '''                <section class="filters-area">
                    <div class="filters-heading">
                        <div>
                            <h3>Filtros de consulta</h3>
                            <p>Delimita los registros por ubicación, documento y periodo.</p>
                        </div>
                        <button type="button" id="limpiarFiltros" class="clear-filters">
                            Limpiar filtros
                        </button>
                    </div>

                    <div class="filters-grid">
                        <label class="filter-control">
                            <span>Departamento</span>
                            <select id="filtroDepartamento">
                                <option value="">Todos</option>
                            </select>
                        </label>
                        <label class="filter-control">
                            <span>Provincia</span>
                            <select id="filtroProvincia" disabled>
                                <option value="">Todas</option>
                            </select>
                        </label>
                        <label class="filter-control">
                            <span>Distrito</span>
                            <select id="filtroDistrito" disabled>
                                <option value="">Todos</option>
                            </select>
                        </label>
                        <label class="filter-control">
                            <span>Tipo de documento</span>
                            <select id="filtroTipo">
                                <option value="">Todos</option>
                            </select>
                        </label>
                        <label class="filter-control">
                            <span>Decisión administrativa</span>
                            <select id="filtroDecision">
                                <option value="">Todas</option>
                            </select>
                        </label>
                    </div>

                    <div class="date-filter">
                        <div class="date-filter-title">Periodo de consulta</div>
                        <div class="filters-grid date-grid">
                            <label class="filter-control">
                                <span>Fecha que se consultará</span>
                                <select id="fechaCampo">
                                    <option value="fecha_emision">Fecha de emisión</option>
                                    <option value="fecha_ingreso">Fecha de ingreso</option>
                                    <option value="fecha_informe" disabled>Fecha del informe (sin datos)</option>
                                </select>
                            </label>
                            <label class="filter-control">
                                <span>Tipo de periodo</span>
                                <select id="periodoFecha">
                                    <option value="">Sin filtro de fecha</option>
                                    <option value="anio">Año completo</option>
                                    <option value="mes">Mes específico</option>
                                    <option value="rango">Rango de fechas</option>
                                </select>
                            </label>
                            <label class="filter-control" id="grupoAnio" hidden>
                                <span>Año</span>
                                <input id="fechaAnio" type="number" min="1900" max="2200" placeholder="Ej. 2026">
                            </label>
                            <label class="filter-control" id="grupoMes" hidden>
                                <span>Mes</span>
                                <select id="fechaMes">
                                    <option value="">Seleccionar mes</option>
                                    <option value="1">Enero</option>
                                    <option value="2">Febrero</option>
                                    <option value="3">Marzo</option>
                                    <option value="4">Abril</option>
                                    <option value="5">Mayo</option>
                                    <option value="6">Junio</option>
                                    <option value="7">Julio</option>
                                    <option value="8">Agosto</option>
                                    <option value="9">Septiembre</option>
                                    <option value="10">Octubre</option>
                                    <option value="11">Noviembre</option>
                                    <option value="12">Diciembre</option>
                                </select>
                            </label>
                            <label class="filter-control" id="grupoDesde" hidden>
                                <span>Desde</span>
                                <input id="fechaDesde" type="date">
                            </label>
                            <label class="filter-control" id="grupoHasta" hidden>
                                <span>Hasta</span>
                                <input id="fechaHasta" type="date">
                            </label>
                        </div>
                    </div>
                </section>

'''

contenido = contenido.replace(marcador, bloque + marcador, 1)
html.write_text(contenido, encoding="utf-8")

codigo_js = r'''const columnas = [
    ["numero", "N.º"],
    ["tipo_documento", "Tipo de documento"],
    ["numero_resolucion_directoral", "N.º de Resolución Directoral"],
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
        limite,
        buscar: document.getElementById("buscar").value.trim()
    });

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
        `<tr><td class="empty" colspan="18">Consultando registros...</td></tr>`;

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
                `<tr><td class="empty" colspan="18">No se encontraron registros.</td></tr>`;
            return;
        }

        filas.innerHTML = datos.registros.map(registro => `
            <tr>${columnas.map(([campo]) => {
                let valor = registro[campo] ?? "";
                if (campo === "tipo_documento") valor = normalizarTipo(valor);
                return `<td title="${escaparHTML(valor)}">${escaparHTML(valor)}</td>`;
            }).join("")}</tr>
        `).join("");

    } catch (error) {
        console.error(error);
        filas.innerHTML =
            `<tr><td class="empty" colspan="18">${escaparHTML(error.message)}</td></tr>`;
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

    document.getElementById("buscar").addEventListener("input", () => {
        clearTimeout(temporizadorBusqueda);
        temporizadorBusqueda = setTimeout(aplicarFiltros, 350);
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
            "fechaDesde", "fechaHasta", "buscar"
        ].forEach(id => document.getElementById(id).value = "");

        document.getElementById("fechaCampo").value = "fecha_emision";
        document.getElementById("periodoFecha").value = "";
        actualizarControlesFecha();

        await cargarCatalogos();
        aplicarFiltros();
    });
});
'''

js.write_text(codigo_js, encoding="utf-8")

estilos = r'''

/* Filtros de consulta */
.filters-area {
    padding: 18px 20px 20px;
    border-top: 1px solid #e9eef3;
    border-bottom: 1px solid #e9eef3;
    background: #fbfcfe;
}
.filters-heading {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 15px;
    margin-bottom: 16px;
}
.filters-heading h3 {
    margin: 0;
    color: #344b63;
    font-size: 13px;
}
.filters-heading p {
    margin: 5px 0 0;
    color: #8795a6;
    font-size: 10px;
}
.filters-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(150px, 1fr));
    gap: 13px;
}
.filter-control {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
}
.filter-control span {
    color: #65788c;
    font-size: 10px;
    font-weight: 600;
}
.filter-control select,
.filter-control input {
    width: 100%;
    height: 36px;
    padding: 0 10px;
    border: 1px solid #dfe6ed;
    border-radius: 5px;
    background: #fff;
    color: #34485e;
    font: inherit;
    font-size: 11px;
    min-width: 0;
}
.filter-control select:focus,
.filter-control input:focus {
    outline: none;
    border-color: #7ba6cf;
    box-shadow: 0 0 0 3px #e8f1fa;
}
.filter-control select:disabled {
    background: #f1f3f5;
    color: #9aa6b2;
    cursor: not-allowed;
}
.date-filter {
    margin-top: 18px;
    padding-top: 16px;
    border-top: 1px solid #e9eef3;
}
.date-filter-title {
    margin-bottom: 13px;
    color: #344b63;
    font-size: 12px;
    font-weight: 700;
}
.date-grid {
    grid-template-columns: repeat(3, minmax(150px, 1fr));
}
.clear-filters {
    border: 1px solid #dce4ec;
    background: #fff;
    color: #49627c;
    border-radius: 5px;
    padding: 8px 12px;
    font-size: 10px;
    cursor: pointer;
    white-space: nowrap;
}
.clear-filters:hover {
    background: #edf4fa;
    border-color: #b9cde0;
}
.filter-control[hidden] {
    display: none !important;
}

@media(max-width: 950px) {
    .filters-grid,
    .date-grid {
        grid-template-columns: repeat(2, minmax(140px, 1fr));
    }
}
@media(max-width: 600px) {
    .filters-heading {
        align-items: flex-start;
        flex-direction: column;
    }
    .filters-grid,
    .date-grid {
        grid-template-columns: 1fr;
    }
}
'''

css.write_text(css.read_text(encoding="utf-8") + estilos, encoding="utf-8")

print("INTERFAZ ACTUALIZADA: filtros documentales, geográficos y de fechas.")
