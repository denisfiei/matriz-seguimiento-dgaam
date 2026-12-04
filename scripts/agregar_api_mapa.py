from pathlib import Path
from datetime import datetime

ruta = Path("app.py")
texto = ruta.read_text(encoding="utf-8")

if "@app.route(\"/api/mapa\")" in texto:
    raise SystemExit("La API del mapa ya existe. No se realizaron cambios.")

if "from functools import lru_cache" not in texto:
    texto = texto.replace(
        "from pathlib import Path",
        "from pathlib import Path\nimport csv\nfrom functools import lru_cache"
    )

bloque = r'''

@lru_cache(maxsize=1)
def obtener_datos_mapa():
    """Construye los conteos territoriales usando UBIGEO y equivalencias validadas."""

    def normalizar(valor):
        return " ".join(str(valor or "").strip().upper().split())

    catalogo_path = BASE / "datos" / "catalogos" / "ubigeo_inei.csv"
    equivalencias_path = BASE / "datos" / "catalogos" / "equivalencias_ubigeo.csv"

    ubicaciones = {}
    with catalogo_path.open("r", encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo, delimiter=";"):
            clave = (
                normalizar(fila["DEPARTAMENTO"]),
                normalizar(fila["PROVINCIA"]),
                normalizar(fila["DISTRITO"])
            )
            ubicaciones[clave] = {
                "ubigeo": fila["UBIGEO_INEI"].strip(),
                "departamento": clave[0],
                "provincia": clave[1],
                "distrito": clave[2]
            }

    equivalencias = {}
    with equivalencias_path.open("r", encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            if normalizar(fila.get("estado_validacion")) != "VALIDADA":
                continue

            origen = (
                normalizar(fila.get("departamento_origen")),
                normalizar(fila.get("provincia_origen")),
                normalizar(fila.get("distrito_origen"))
            )
            destino = (
                normalizar(fila.get("departamento_inei")),
                normalizar(fila.get("provincia_inei")),
                normalizar(fila.get("distrito_inei"))
            )
            equivalencias[origen] = destino

    departamentos = {}
    provincias = {}
    distritos = {}
    sin_ubicacion = 0
    sin_ubigeo = 0

    with conectar() as db:
        filas = db.execute("""
            SELECT departamento, provincia, distrito
            FROM registros
        """).fetchall()

    for fila in filas:
        original = (
            normalizar(fila["departamento"]),
            normalizar(fila["provincia"]),
            normalizar(fila["distrito"])
        )

        if not all(original):
            sin_ubicacion += 1
            continue

        clave = equivalencias.get(original, original)
        territorio = ubicaciones.get(clave)

        if territorio is None:
            sin_ubigeo += 1
            continue

        codigo = territorio["ubigeo"]
        codigo_departamento = codigo[:2]
        codigo_provincia = codigo[:4]

        departamentos.setdefault(codigo_departamento, {
            "ubigeo": codigo_departamento,
            "nombre": territorio["departamento"],
            "total": 0
        })
        departamentos[codigo_departamento]["total"] += 1

        provincias.setdefault(codigo_provincia, {
            "ubigeo": codigo_provincia,
            "departamento_ubigeo": codigo_departamento,
            "departamento": territorio["departamento"],
            "nombre": territorio["provincia"],
            "total": 0
        })
        provincias[codigo_provincia]["total"] += 1

        distritos.setdefault(codigo, {
            "ubigeo": codigo,
            "provincia_ubigeo": codigo_provincia,
            "departamento_ubigeo": codigo_departamento,
            "departamento": territorio["departamento"],
            "provincia": territorio["provincia"],
            "nombre": territorio["distrito"],
            "total": 0
        })
        distritos[codigo]["total"] += 1

    return {
        "departamentos": sorted(
            departamentos.values(), key=lambda x: x["nombre"]
        ),
        "provincias": sorted(
            provincias.values(), key=lambda x: (x["departamento"], x["nombre"])
        ),
        "distritos": sorted(
            distritos.values(), key=lambda x: (
                x["departamento"], x["provincia"], x["nombre"]
            )
        ),
        "sin_ubicacion": sin_ubicacion,
        "sin_ubigeo": sin_ubigeo,
        "total_vinculado": sum(x["total"] for x in departamentos.values())
    }


@app.route("/api/mapa")
def api_mapa():
    nivel = request.args.get("nivel", "departamento").strip().lower()
    departamento = request.args.get("departamento", "").strip()
    provincia = request.args.get("provincia", "").strip()

    if nivel not in ("departamento", "provincia", "distrito"):
        return jsonify({"error": "Nivel territorial no válido"}), 400

    datos = obtener_datos_mapa()

    if nivel == "departamento":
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
        "elementos": items,
        "total_vinculado": datos["total_vinculado"],
        "sin_ubicacion": datos["sin_ubicacion"],
        "sin_ubigeo": datos["sin_ubigeo"]
    })


'''

marcador = '\nif __name__ == "__main__":'
if marcador not in texto:
    raise SystemExit("No se encontró el bloque principal de la aplicación.")

respaldo = ruta.with_name(
    f"app_antes_mapa_{datetime.now():%Y%m%d_%H%M%S}.py"
)
respaldo.write_text(ruta.read_text(encoding="utf-8"), encoding="utf-8")

texto = texto.replace(marcador, bloque + marcador)
ruta.write_text(texto, encoding="utf-8")

print("API TERRITORIAL INCORPORADA")
print("Respaldo:", respaldo)
