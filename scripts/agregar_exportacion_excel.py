from pathlib import Path
from datetime import datetime

base = Path(".")
app = base / "app.py"
html = base / "dashboard/templates/registros.html"
js = base / "dashboard/static/js/registros.js"
css = base / "dashboard/static/css/registros.css"

archivos = [app, html, js, css]
sello = datetime.now().strftime("%Y%m%d_%H%M%S")

for archivo in archivos:
    copia = archivo.with_name(
        archivo.stem + "_antes_excel_" + sello + archivo.suffix
    )
    copia.write_bytes(archivo.read_bytes())
    print("COPIA:", copia)

# 1. Backend
contenido = app.read_text(encoding="utf-8")

contenido = contenido.replace(
    "from flask import Flask, jsonify, render_template, request",
    "from flask import Flask, jsonify, render_template, request, send_file\n"
    "from io import BytesIO\n"
    "from openpyxl import Workbook\n"
    "from openpyxl.styles import Font, PatternFill, Alignment"
)

ancla = '''    where = " WHERE " + " AND ".join(condiciones) if condiciones else ""

    with conectar() as db:
        total = db.execute(
'''

nuevo = '''    where = " WHERE " + " AND ".join(condiciones) if condiciones else ""

    # Exportación completa de los resultados filtrados.
    if request.args.get("formato") == "excel":
        with conectar() as db:
            filas_excel = db.execute(
                "SELECT " + ", ".join(f'"{c}"' for c in CAMPOS) +
                " FROM registros" + where + " ORDER BY id",
                parametros
            ).fetchall()

        libro = Workbook()
        hoja = libro.active
        hoja.title = "Matriz documental"
        hoja.append(CAMPOS)

        for celda in hoja[1]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill(
                fill_type="solid", fgColor="142D4E"
            )
            celda.alignment = Alignment(
                horizontal="center", vertical="center", wrap_text=True
            )

        for fila in filas_excel:
            hoja.append([
                "" if fila[c] is None else str(fila[c])
                for c in CAMPOS
            ])

        for fila in hoja.iter_rows(min_row=2):
            for celda in fila:
                celda.number_format = "@"
                celda.alignment = Alignment(vertical="top")

        hoja.freeze_panes = "A2"
        hoja.auto_filter.ref = hoja.dimensions
        hoja.row_dimensions[1].height = 32

        for columna in hoja.columns:
            letra = columna[0].column_letter
            ancho = max(
                len(str(celda.value or "")) for celda in columna
            )
            hoja.column_dimensions[letra].width = min(
                max(ancho + 2, 12), 45
            )

        salida = BytesIO()
        libro.save(salida)
        salida.seek(0)

        nombre = (
            "matriz_dgaam_"
            + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            + ".xlsx"
        )

        return send_file(
            salida,
            mimetype=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            as_attachment=True,
            download_name=nombre
        )

    with conectar() as db:
        total = db.execute(
'''

if ancla not in contenido:
    raise SystemExit("ERROR: No se encontró el bloque de consulta en app.py")

contenido = contenido.replace(ancla, nuevo, 1)
app.write_text(contenido, encoding="utf-8")

# 2. Botón en la interfaz
contenido = html.read_text(encoding="utf-8")

ancla = '''                </div>

                <section class="filters-area">'''

nuevo = '''                    <button type="button" id="exportarExcel" class="export-button">
                        Exportar a Excel
                    </button>
                </div>

                <section class="filters-area">'''

if ancla not in contenido:
    raise SystemExit("ERROR: No se encontró la ubicación del botón en registros.html")

contenido = contenido.replace(ancla, nuevo, 1)
html.write_text(contenido, encoding="utf-8")

# 3. Función JavaScript
contenido = js.read_text(encoding="utf-8")

codigo_js = '''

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
'''

if "async function exportarExcel()" in contenido:
    raise SystemExit("ERROR: La función de exportación ya existe en registros.js")

contenido += codigo_js
js.write_text(contenido, encoding="utf-8")

# 4. Estilos
contenido = css.read_text(encoding="utf-8")

contenido += '''

/* Exportación de la matriz documental */
.export-button {
    border: 0;
    border-radius: 6px;
    padding: 10px 15px;
    background: #1d704b;
    color: #ffffff;
    font-size: 12px;
    font-weight: 650;
    cursor: pointer;
    white-space: nowrap;
    transition: background .2s;
}

.export-button:hover {
    background: #155c3c;
}

.export-button:disabled {
    opacity: .65;
    cursor: wait;
}

@media (max-width: 700px) {
    .export-button {
        width: 100%;
    }
}
'''

css.write_text(contenido, encoding="utf-8")

print("\nEXPORTACIÓN EXCEL INCORPORADA.")
