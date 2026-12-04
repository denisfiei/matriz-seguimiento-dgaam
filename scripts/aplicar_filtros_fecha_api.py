from pathlib import Path
from datetime import datetime
import re
import shutil

archivo = Path("app.py")
contenido = archivo.read_text(encoding="utf-8")

patron = r'@app\.route\("/api/registros"\)\ndef registros\(\):.*?(?=@app\.route\("/api/catalogos"\))'

nuevo = '''@app.route("/api/registros")
def registros():
    pagina = max(request.args.get("pagina", 1, type=int), 1)
    limite = min(max(request.args.get("limite", 50, type=int), 1), 200)
    busqueda = request.args.get("buscar", "").strip()

    # Campo de fecha permitido
    campo_fecha = request.args.get("fecha_campo", "fecha_emision").strip()
    campos_fecha = ["fecha_emision", "fecha_ingreso", "fecha_informe"]

    if campo_fecha not in campos_fecha:
        return jsonify({"error": "Campo de fecha no válido"}), 400

    anio = request.args.get("fecha_anio", "").strip()
    mes = request.args.get("fecha_mes", "").strip()
    desde = request.args.get("fecha_desde", "").strip()
    hasta = request.args.get("fecha_hasta", "").strip()

    # Validación de parámetros
    if anio and not re.fullmatch(r"\\\\d{4}", anio):
        return jsonify({"error": "El año debe tener cuatro dígitos"}), 400

    if mes and (not mes.isdigit() or not 1 <= int(mes) <= 12):
        return jsonify({"error": "El mes debe estar entre 1 y 12"}), 400

    if mes and not anio:
        return jsonify({"error": "Para filtrar por mes también debe indicar el año"}), 400

    try:
        if desde:
            datetime.strptime(desde, "%Y-%m-%d")
        if hasta:
            datetime.strptime(hasta, "%Y-%m-%d")
        if desde and hasta and desde > hasta:
            return jsonify({"error": "La fecha inicial no puede ser posterior a la final"}), 400
    except ValueError:
        return jsonify({"error": "El rango debe usar fechas válidas"}), 400

    condiciones = []
    parametros = []

    if busqueda:
        condiciones.append("(" + " OR ".join(
            f'"{campo}" LIKE ?' for campo in CAMPOS
        ) + ")")
        parametros.extend([f"%{busqueda}%"] * len(CAMPOS))

    # Convierte DD/MM/AAAA a AAAA-MM-DD solo durante la consulta.
    columna = f'"{campo_fecha}"'
    fecha_iso = (
        f"CASE WHEN length(trim({columna})) = 10 "
        f"AND {columna} GLOB '[0-3][0-9]/[0-1][0-9]/[0-9][0-9][0-9][0-9]' "
        f"THEN substr({columna}, 7, 4) || '-' || "
        f"substr({columna}, 4, 2) || '-' || substr({columna}, 1, 2) "
        f"ELSE NULL END"
    )

    if anio:
        condiciones.append(f"substr(({fecha_iso}), 1, 4) = ?")
        parametros.append(anio)

    if mes:
        condiciones.append(f"substr(({fecha_iso}), 6, 2) = ?")
        parametros.append(f"{int(mes):02d}")

    if desde:
        condiciones.append(f"({fecha_iso}) >= ?")
        parametros.append(desde)

    if hasta:
        condiciones.append(f"({fecha_iso}) <= ?")
        parametros.append(hasta)

    where = " WHERE " + " AND ".join(condiciones) if condiciones else ""

    with conectar() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM registros" + where, parametros
        ).fetchone()[0]

        filas = db.execute(
            "SELECT " + ", ".join(f'"{c}"' for c in CAMPOS) +
            " FROM registros" + where +
            " ORDER BY id LIMIT ? OFFSET ?",
            parametros + [limite, (pagina - 1) * limite]
        ).fetchall()

    return jsonify({
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "registros": [dict(fila) for fila in filas]
    })


'''

if not re.search(patron, contenido, flags=re.S):
    raise SystemExit("No se encontró el bloque esperado de /api/registros. No se modificó app.py.")

marca = datetime.now().strftime("%Y%m%d_%H%M%S")
respaldo = Path(f"app_antes_filtros_fecha_{marca}.py")
shutil.copy2(archivo, respaldo)

actualizado = re.sub(patron, nuevo, contenido, count=1, flags=re.S)
archivo.write_text(actualizado, encoding="utf-8")

print("CAMBIO APLICADO")
print("Respaldo:", respaldo)
