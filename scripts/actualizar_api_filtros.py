from pathlib import Path

archivo = Path("app.py")
contenido = archivo.read_text(encoding="utf-8")

inicio = contenido.find('@app.route("/api/registros")')
fin = contenido.find('@app.route("/registros")', inicio)

if inicio == -1 or fin == -1:
    raise SystemExit("ERROR: No se encontraron los límites esperados. No se modificó app.py.")

nuevo = r'''@app.route("/api/registros")
def registros():
    import datetime as dt

    pagina = max(request.args.get("pagina", 1, type=int), 1)
    limite = min(max(request.args.get("limite", 50, type=int), 1), 200)
    busqueda = request.args.get("buscar", "").strip()

    departamento = request.args.get("departamento", "").strip()
    provincia = request.args.get("provincia", "").strip()
    distrito = request.args.get("distrito", "").strip()
    tipo = request.args.get("tipo_documento", "").strip()
    decision = request.args.get("decision", "").strip()

    fecha_campo = request.args.get("fecha_campo", "").strip()
    periodo = request.args.get("periodo", "").strip()
    anio = request.args.get("anio", "").strip()
    mes = request.args.get("mes", "").strip()
    desde = request.args.get("desde", "").strip()
    hasta = request.args.get("hasta", "").strip()

    condiciones = []
    parametros = []

    if busqueda:
        condiciones.append("(" + " OR ".join(
            f'"{campo}" LIKE ?' for campo in CAMPOS
        ) + ")")
        parametros.extend([f"%{busqueda}%"] * len(CAMPOS))

    for campo, valor in [
        ("departamento", departamento),
        ("provincia", provincia),
        ("distrito", distrito),
        ("decision_administrativa", decision)
    ]:
        if valor:
            condiciones.append(f'"{campo}" = ?')
            parametros.append(valor)

    if tipo:
        if tipo.upper().replace(" ", "") == "OF-DEAM":
            condiciones.append(
                "REPLACE(UPPER(tipo_documento), ' ', '') = ?"
            )
            parametros.append("OF-DEAM")
        else:
            condiciones.append("tipo_documento = ?")
            parametros.append(tipo)

    campos_fecha = {
        "fecha_emision",
        "fecha_ingreso",
        "fecha_informe"
    }

    if periodo:
        if fecha_campo not in campos_fecha:
            return jsonify({"error": "Campo de fecha no válido"}), 400

        # Las fechas almacenadas tienen formato DD/MM/AAAA.
        expresion_fecha = (
            f"(substr(trim({fecha_campo}), 7, 4) || '-' || "
            f"substr(trim({fecha_campo}), 4, 2) || '-' || "
            f"substr(trim({fecha_campo}), 1, 2))"
        )

        if periodo == "anio":
            if len(anio) != 4 or not anio.isdigit():
                return jsonify({"error": "El año debe tener cuatro dígitos"}), 400

            fecha_inicio = f"{anio}-01-01"
            fecha_fin = f"{int(anio) + 1:04d}-01-01"

        elif periodo == "mes":
            if len(anio) != 4 or not anio.isdigit():
                return jsonify({"error": "El año debe tener cuatro dígitos"}), 400

            if not mes.isdigit() or not 1 <= int(mes) <= 12:
                return jsonify({"error": "El mes debe estar entre 1 y 12"}), 400

            numero_mes = int(mes)
            fecha_inicio = f"{anio}-{numero_mes:02d}-01"

            if numero_mes == 12:
                fecha_fin = f"{int(anio) + 1:04d}-01-01"
            else:
                fecha_fin = f"{anio}-{numero_mes + 1:02d}-01"

        elif periodo == "rango":
            try:
                fecha_desde = dt.datetime.strptime(desde, "%Y-%m-%d").date()
                fecha_hasta = dt.datetime.strptime(hasta, "%Y-%m-%d").date()
            except ValueError:
                return jsonify({"error": "Las fechas del rango no son válidas"}), 400

            if fecha_desde > fecha_hasta:
                return jsonify({"error": "La fecha inicial no puede ser posterior a la final"}), 400

            fecha_inicio = fecha_desde.isoformat()
            fecha_fin = (fecha_hasta + dt.timedelta(days=1)).isoformat()

        else:
            return jsonify({"error": "Tipo de periodo no válido"}), 400

        condiciones.append(
            f'length(trim("{fecha_campo}")) = 10 '
            f'AND substr(trim("{fecha_campo}"), 3, 1) = "/" '
            f'AND substr(trim("{fecha_campo}"), 6, 1) = "/" '
            f'AND {expresion_fecha} >= ? '
            f'AND {expresion_fecha} < ?'
        )
        parametros.extend([fecha_inicio, fecha_fin])

    where = " WHERE " + " AND ".join(condiciones) if condiciones else ""

    with conectar() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM registros" + where,
            parametros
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


@app.route("/api/catalogos")
def catalogos():
    departamento = request.args.get("departamento", "").strip()
    provincia = request.args.get("provincia", "").strip()

    with conectar() as db:
        resultado = {}

        consultas = {
            "departamentos": (
                "SELECT DISTINCT departamento FROM registros "
                "WHERE departamento <> '' ORDER BY departamento",
                []
            ),
            "provincias": (
                "SELECT DISTINCT provincia FROM registros "
                "WHERE provincia <> '' "
                "AND (? = '' OR departamento = ?) "
                "ORDER BY provincia",
                [departamento, departamento]
            ),
            "distritos": (
                "SELECT DISTINCT distrito FROM registros "
                "WHERE distrito <> '' "
                "AND (? = '' OR departamento = ?) "
                "AND (? = '' OR provincia = ?) "
                "ORDER BY distrito",
                [departamento, departamento, provincia, provincia]
            ),
            "tipo_documento": (
                "SELECT DISTINCT "
                "CASE WHEN REPLACE(UPPER(tipo_documento), ' ', '') = 'OF-DEAM' "
                "THEN 'OF-DEAM' ELSE tipo_documento END AS tipo "
                "FROM registros WHERE tipo_documento <> '' ORDER BY tipo",
                []
            ),
            "decision_administrativa": (
                "SELECT DISTINCT decision_administrativa FROM registros "
                "WHERE decision_administrativa <> '' "
                "ORDER BY decision_administrativa",
                []
            )
        }

        for nombre, (sql, parametros) in consultas.items():
            filas = db.execute(sql, parametros).fetchall()
            resultado[nombre] = [fila[0] for fila in filas]

    return jsonify(resultado)


'''

contenido_nuevo = contenido[:inicio] + nuevo + contenido[fin:]
archivo.write_text(contenido_nuevo, encoding="utf-8")
print("CAMBIO APLICADO: rutas de registros y catálogos actualizadas.")
