from pathlib import Path
from datetime import datetime
import shutil
import sys

base = Path(__file__).resolve().parent.parent

archivos = [
    base / "dashboard/static/js/dashboard.js",
    base / "scripts/actualizar_mapa_interactivo.py",
]

bloque_anterior = '''                cargarNivelMapa().catch(mostrarErrorMapa);

            } else if (mapaNivel === "provincia") {
                mapaProvincia = id;
                mapaNivel = "distrito";

                cargarNivelMapa().catch(mostrarErrorMapa);'''

bloque_nuevo = '''                cargarNivelMapa()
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
                    .catch(mostrarErrorMapa);'''

anterior_funcion = '''function mostrarErrorMapa(error) {'''

nueva_funcion = '''function mostrarDetalleTerritorio(id, nombre, total, distritos, nivel) {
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

function mostrarErrorMapa(error) {'''

for archivo in archivos:
    contenido = archivo.read_text(encoding="utf-8")

    if contenido.count(bloque_anterior) != 1:
        print(f"ERROR: No se encontró exactamente una sección de clic en {archivo}")
        sys.exit(1)

    if contenido.count(anterior_funcion) != 1:
        print(f"ERROR: No se encontró exactamente una ubicación para la función en {archivo}")
        sys.exit(1)

    contenido_nuevo = contenido.replace(bloque_anterior, bloque_nuevo, 1)
    contenido_nuevo = contenido_nuevo.replace(anterior_funcion, nueva_funcion, 1)

    respaldo = archivo.with_name(
        f"{archivo.stem}_antes_resumen_territorial_{datetime.now():%Y%m%d_%H%M%S}{archivo.suffix}"
    )
    shutil.copy2(archivo, respaldo)
    archivo.write_text(contenido_nuevo, encoding="utf-8")

    print("Actualizado:", archivo.relative_to(base))
    print("Respaldo:", respaldo.name)

print()
print("CORRECCIÓN DEL RESUMEN TERRITORIAL COMPLETADA")
