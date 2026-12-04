from pathlib import Path
from datetime import datetime
import shutil
import sys

archivo = Path(__file__).resolve().parent / "actualizar_mapa_interactivo.py"
contenido = archivo.read_text(encoding="utf-8")

anterior_geo = """    let features = mapaGeoJSON.features;

    if (mapaNivel === "provincia") {"""

nuevo_geo = """    const codigosValidos = new Set(
        (datos.distritos || []).map(x => String(x.ubigeo))
    );

    let features = mapaGeoJSON.features.filter(
        f => codigosValidos.has(String(f.properties.ubigeo))
    );

    if (mapaNivel === "provincia") {"""

anterior_ruta = """            } else if (nivel === "provincia" && mapaDepartamento) {
                mapaNivel = "provincia";
                mapaProvincia = null;
            }

            cargarNivelMapa().catch(mostrarErrorMapa);"""

nuevo_ruta = """            } else if (nivel === "provincia" && mapaDepartamento) {
                mapaNivel = "provincia";
                mapaProvincia = null;
            } else if (nivel === "distrito" && mapaProvincia) {
                mapaNivel = "provincia";
                mapaProvincia = null;
            }

            cargarNivelMapa().catch(mostrarErrorMapa);"""

if contenido.count(anterior_geo) != 1:
    print("ERROR: No se encontró exactamente una sección de filtrado GeoJSON.")
    sys.exit(1)

if contenido.count(anterior_ruta) != 1:
    print("ERROR: No se encontró exactamente una sección de navegación.")
    sys.exit(1)

respaldo = archivo.with_name(
    f"{archivo.stem}_antes_correcciones_{datetime.now():%Y%m%d_%H%M%S}.py"
)
shutil.copy2(archivo, respaldo)

contenido = contenido.replace(anterior_geo, nuevo_geo, 1)
contenido = contenido.replace(anterior_ruta, nuevo_ruta, 1)

archivo.write_text(contenido, encoding="utf-8")

print("CORRECCIONES APLICADAS AL ACTUALIZADOR")
print("Respaldo:", respaldo.name)
print("Filtro de UBIGEO oficial: corregido")
print("Navegación de provincia desde distrito: corregida")
