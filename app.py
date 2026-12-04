from pathlib import Path
import csv
from functools import lru_cache
from datetime import datetime, timedelta
import json
import secrets
import hmac
import sqlite3
from flask import Flask, jsonify, render_template, request, send_file, session, redirect, url_for
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from waitress import serve
from werkzeug.security import check_password_hash

BASE = Path(__file__).resolve().parent
DB = BASE / "database" / "matriz_dgaam.db"

app = Flask(
    __name__,
    template_folder="dashboard/templates",
    static_folder="dashboard/static",

    static_url_path="/static"
)

# MATRIZ_AUTH_BLOCK_V1
AUTH_DIR = BASE / "config"
USERS_FILE = AUTH_DIR / "usuarios.json"
SECRET_FILE = AUTH_DIR / "flask_secret.key"
app.secret_key = SECRET_FILE.read_text(encoding="utf-8").strip()
app.config.update(
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # Cloudflare transporta el acceso externo mediante HTTPS.
    # False permite tambi?n probar la aplicaci?n local por 127.0.0.1.
    SESSION_COOKIE_SECURE=False,
)

def cargar_usuarios():
    if not USERS_FILE.exists():
        return {}
    return json.loads(USERS_FILE.read_text(encoding="utf-8"))

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        token_formulario = request.form.get("csrf_token", "")
        token_sesion = session.get("csrf_token", "")
        if not token_formulario or not token_sesion or not hmac.compare_digest(token_formulario, token_sesion):
            error = "La sesi?n del formulario venci?. Recarga la p?gina e int?ntalo nuevamente."
        else:
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            hash_guardado = cargar_usuarios().get(email)
            if hash_guardado and check_password_hash(hash_guardado, password):
                destino = request.args.get("next", "/")
                if not destino.startswith("/") or destino.startswith("//"):
                    destino = "/"
                session.clear()
                session.permanent = True
                session["usuario"] = email
                return redirect(destino)
            error = "Correo o contrase?a incorrectos."
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return render_template("login.html", error=error)

@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.before_request
def exigir_autenticacion():
    if request.endpoint in ("login", "static"):
        return None
    if session.get("usuario"):
        return None
    if request.path.startswith("/api/"):
        return jsonify({"error": "Autenticaci?n requerida"}), 401
    return redirect(url_for("login", next=request.full_path if request.query_string else request.path))



CAMPOS = [
    "numero", "tipo_documento", "numero_documento",
    "numero_resolucion_directoral",
    "fecha_emision", "numero_informe", "fecha_informe",
    "expediente", "fecha_ingreso", "solicitud_numero",
    "administrado", "ruc", "instrumento_ambiental",
    "actividad", "codigo_actividad", "distrito",
    "provincia", "departamento", "decision_administrativa"
]

def conectar():
    conexion = sqlite3.connect(DB, timeout=30)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA busy_timeout=30000")
    return conexion

@app.route("/")
def inicio():
    return render_template("index.html")


def construir_filtros_documentales(args):
    """Construye condiciones comunes para tipo, decisi?n y periodo."""
    condiciones = []
    parametros = []

    tipo = args.get("tipo_documento", "").strip()
    decision = args.get("decision", "").strip()

    if tipo:
        if tipo.upper().replace(" ", "") == "OF-DEAM":
            condiciones.append(
                "REPLACE(UPPER(tipo_documento), ' ', '') = ?"
            )
            parametros.append("OF-DEAM")
        else:
            condiciones.append("tipo_documento = ?")
            parametros.append(tipo)

    if decision:
        condiciones.append("decision_administrativa = ?")
        parametros.append(decision)

    campo = args.get("fecha_campo", "fecha_emision").strip()
    periodo = args.get("periodo", "").strip()

    if periodo:
        if campo not in ("fecha_emision", "fecha_ingreso", "fecha_informe"):
            return None, None, "Campo de fecha no v?lido"

        expresion = (
            f"(substr(trim({campo}), 7, 4) || '-' || "
            f"substr(trim({campo}), 4, 2) || '-' || "
            f"substr(trim({campo}), 1, 2))"
        )

        anio = args.get("anio", "").strip()
        mes = args.get("mes", "").strip()

        if periodo == "anio":
            if len(anio) != 4 or not anio.isdigit():
                return None, None, "El a?o debe tener cuatro d?gitos"
            fecha_inicio = f"{anio}-01-01"
            fecha_fin = f"{int(anio) + 1:04d}-01-01"

        elif periodo == "mes":
            if len(anio) != 4 or not anio.isdigit():
                return None, None, "El a?o debe tener cuatro d?gitos"
            if not mes.isdigit() or not 1 <= int(mes) <= 12:
                return None, None, "El mes debe estar entre 1 y 12"

            numero_mes = int(mes)
            fecha_inicio = f"{anio}-{numero_mes:02d}-01"
            if numero_mes == 12:
                fecha_fin = f"{int(anio) + 1:04d}-01-01"
            else:
                fecha_fin = f"{anio}-{numero_mes + 1:02d}-01"

        elif periodo == "rango":
            try:
                desde = datetime.strptime(
                    args.get("desde", "").strip(), "%Y-%m-%d"
                ).date()
                hasta = datetime.strptime(
                    args.get("hasta", "").strip(), "%Y-%m-%d"
                ).date()
            except ValueError:
                return None, None, "Las fechas del rango no son v?lidas"

            if desde > hasta:
                return None, None, (
                    "La fecha inicial no puede ser posterior a la final"
                )

            fecha_inicio = desde.isoformat()
            fecha_fin = (hasta + timedelta(days=1)).isoformat()

        else:
            return None, None, "Tipo de periodo no v?lido"

        condiciones.append(
            f'length(trim("{campo}")) = 10 '
            f'AND substr(trim("{campo}"), 3, 1) = "/" '
            f'AND substr(trim("{campo}"), 6, 1) = "/" '
            f'AND {expresion} >= ? AND {expresion} < ?'
        )
        parametros.extend([fecha_inicio, fecha_fin])

    return condiciones, parametros, None


def construir_where(condiciones):
    return " WHERE " + " AND ".join(condiciones) if condiciones else ""


def agregar_filtros_territoriales(args, condiciones, parametros):
    """Agrega filtros territoriales sin interferir con la navegaci?n UBIGEO."""
    for campo, clave in (
        ("departamento", "filtro_departamento"),
        ("provincia", "filtro_provincia"),
        ("distrito", "filtro_distrito")
    ):
        valor = args.get(clave, "").strip()
        if valor:
            condiciones.append(f'"{campo}" = ?')
            parametros.append(valor)


@app.route("/api/resumen")
def resumen():
    condiciones, parametros, error = construir_filtros_documentales(request.args)
    if error:
        return jsonify({"error": error}), 400

    agregar_filtros_territoriales(request.args, condiciones, parametros)
    where = construir_where(condiciones)

    with conectar() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM registros" + where,
            parametros
        ).fetchone()[0]

        solicitudes_condiciones = condiciones + ["solicitud_numero <> ''"]
        solicitudes = db.execute(
            "SELECT COUNT(DISTINCT solicitud_numero) FROM registros"
            + construir_where(solicitudes_condiciones),
            parametros
        ).fetchone()[0]

        documentos_condiciones = condiciones + ["tipo_documento <> ''"]
        documentos = db.execute(
            "SELECT COUNT(*) FROM registros"
            + construir_where(documentos_condiciones),
            parametros
        ).fetchone()[0]

        departamentos = db.execute("""
            SELECT departamento, COUNT(*) AS total
            FROM registros
        """ + where + ( " AND " if where else " WHERE " ) +
            "departamento <> '' GROUP BY departamento ORDER BY total DESC",
            parametros
        ).fetchall()

        tipos = db.execute("""
            SELECT tipo_documento, COUNT(*) AS total
            FROM registros
        """ + where + ( " AND " if where else " WHERE " ) +
            "tipo_documento <> '' GROUP BY tipo_documento ORDER BY total DESC",
            parametros
        ).fetchall()

    return jsonify({
        "total_registros": total,
        "solicitudes_unicas": solicitudes,
        "documentos": documentos,
        "departamentos": [dict(x) for x in departamentos],
        "tipos_documento": [dict(x) for x in tipos]
    })


@app.route("/api/registros")
def registros():
    import datetime as dt

    pagina = max(request.args.get("pagina", 1, type=int), 1)
    limite = min(max(request.args.get("limite", 50, type=int), 1), 200)
    buscar_solicitud = request.args.get("buscar_solicitud", "").strip()
    buscar_documento = request.args.get("buscar_documento", "").strip()
    buscar_expediente = request.args.get("buscar_expediente", "").strip()
    buscar_administrado = request.args.get("buscar_administrado", "").strip()
    buscar_ruc = request.args.get("buscar_ruc", "").strip()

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

    if buscar_solicitud:
        condiciones.append('CAST(COALESCE("solicitud_numero", "") AS TEXT) LIKE ?')
        parametros.append(f"%{buscar_solicitud}%")

    if buscar_documento:
        condiciones.append(
            '("numero_documento" LIKE ? '
            'OR "numero_resolucion_directoral" LIKE ? '
            'OR "numero_informe" LIKE ?)'
        )
        valor = f"%{buscar_documento}%"
        parametros.extend([valor, valor, valor])

    if buscar_expediente:
        condiciones.append('CAST(COALESCE("expediente", "") AS TEXT) LIKE ?')
        parametros.append(f"%{buscar_expediente}%")

    if buscar_administrado:
        condiciones.append('CAST(COALESCE("administrado", "") AS TEXT) LIKE ?')
        parametros.append(f"%{buscar_administrado}%")

    if buscar_ruc:
        condiciones.append('CAST(COALESCE("ruc", "") AS TEXT) LIKE ?')
        parametros.append(f"%{buscar_ruc}%")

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


@app.route("/registros")
def pagina_registros():
    return render_template("registros.html")




@app.route("/api/indicadores")
def api_indicadores():
    campo = request.args.get("fecha_campo", "fecha_emision").strip()
    if campo not in ("fecha_emision", "fecha_ingreso", "fecha_informe"):
        return jsonify({"error": "Campo de fecha no v?lido"}), 400

    condiciones, parametros, error = construir_filtros_documentales(request.args)
    if error:
        return jsonify({"error": error}), 400

    agregar_filtros_territoriales(request.args, condiciones, parametros)
    where = construir_where(condiciones)
    adicional = " AND " if where else " WHERE "

    with conectar() as db:
        total = db.execute(
            "SELECT COUNT(*) FROM registros" + where,
            parametros
        ).fetchone()[0]

        condicion_fecha = (
            f'length(trim("{campo}")) = 10 '
            f'AND substr(trim("{campo}"), 3, 1) = "/" '
            f'AND substr(trim("{campo}"), 6, 1) = "/" '
            f'AND substr(trim("{campo}"), 7, 4) '
            f'GLOB "[0-9][0-9][0-9][0-9]"'
        )

        fechas = db.execute(f"""
            SELECT
                COUNT(*) AS con_fecha,
                MIN(substr("{campo}", 7, 4) || '-' ||
                    substr("{campo}", 4, 2) || '-' ||
                    substr("{campo}", 1, 2)) AS fecha_minima,
                MAX(substr("{campo}", 7, 4) || '-' ||
                    substr("{campo}", 4, 2) || '-' ||
                    substr("{campo}", 1, 2)) AS fecha_maxima
            FROM registros
            {where}{adicional}{condicion_fecha}
        """, parametros).fetchone()

        tipos = db.execute("""
            SELECT
                CASE
                    WHEN REPLACE(UPPER(TRIM(tipo_documento)), ' ', '') = 'OF-DEAM'
                    THEN 'OF-DEAM'
                    ELSE TRIM(tipo_documento)
                END AS etiqueta,
                COUNT(*) AS total
            FROM registros
        """ + where + ( " AND " if where else " WHERE " ) +
            "TRIM(COALESCE(tipo_documento, '')) <> '' "
            "GROUP BY etiqueta ORDER BY total DESC",
            parametros
        ).fetchall()

        decisiones = db.execute("""
            SELECT TRIM(decision_administrativa) AS etiqueta,
                   COUNT(*) AS total
            FROM registros
        """ + where + ( " AND " if where else " WHERE " ) +
            "TRIM(COALESCE(decision_administrativa, '')) <> '' "
            "GROUP BY etiqueta ORDER BY total DESC",
            parametros
        ).fetchall()

        departamentos = db.execute("""
            SELECT TRIM(departamento) AS etiqueta,
                   COUNT(*) AS total
            FROM registros
        """ + where + ( " AND " if where else " WHERE " ) +
            "TRIM(COALESCE(departamento, '')) <> '' "
            "GROUP BY etiqueta ORDER BY total DESC",
            parametros
        ).fetchall()

        evolucion = db.execute(f"""
            SELECT
                substr("{campo}", 7, 4) || '-' ||
                substr("{campo}", 4, 2) AS periodo,
                COUNT(*) AS total
            FROM registros
            {where}{adicional}{condicion_fecha}
              AND substr("{campo}", 4, 2) BETWEEN '01' AND '12'
            GROUP BY periodo
            ORDER BY periodo
        """, parametros).fetchall()

    con_fecha = fechas["con_fecha"]

    return jsonify({
        "total_registros": total,
        "campo_fecha": campo,
        "fechas_con_dato": con_fecha,
        "fechas_sin_dato": total - con_fecha,
        "fecha_minima": fechas["fecha_minima"],
        "fecha_maxima": fechas["fecha_maxima"],
        "tipos_documento": [dict(f) for f in tipos],
        "decisiones": [dict(f) for f in decisiones],
        "departamentos": [dict(f) for f in departamentos],
        "evolucion": [dict(f) for f in evolucion]
    })


@app.route("/indicadores")
def pagina_indicadores():
    return render_template("indicadores.html")



@lru_cache(maxsize=32)
def obtener_datos_mapa(condiciones=(), parametros=()):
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

    where = construir_where(condiciones)

    with conectar() as db:
        filas = db.execute(
            "SELECT departamento, provincia, distrito, tipo_documento "
            "FROM registros" + where,
            list(parametros)
        ).fetchall()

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
            "total": 0,
            "tipos_documento": {}
        })
        distritos[codigo]["total"] += 1

        tipo = str(fila["tipo_documento"] or "").strip()
        if tipo:
            tipo_clave = (
                "OF-DEAM"
                if tipo.upper().replace(" ", "") == "OF-DEAM"
                else tipo
            )
            tipos = distritos[codigo]["tipos_documento"]
            tipos[tipo_clave] = tipos.get(tipo_clave, 0) + 1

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

    condiciones, parametros, error = construir_filtros_documentales(request.args)
    if error:
        return jsonify({"error": error}), 400

    agregar_filtros_territoriales(request.args, condiciones, parametros)
    datos = obtener_datos_mapa(tuple(condiciones), tuple(parametros))

    if nivel == "departamento":
        items = datos["departamentos"]
        distritos_mapa = datos["distritos"]

    elif nivel == "provincia":
        if not departamento:
            return jsonify({"error": "Debe indicar el UBIGEO del departamento"}), 400
        items = [
            x for x in datos["provincias"]
            if x["departamento_ubigeo"] == departamento
        ]
        distritos_mapa = [
            x for x in datos["distritos"]
            if x["departamento_ubigeo"] == departamento
        ]

    else:
        if not provincia:
            return jsonify({"error": "Debe indicar el UBIGEO de la provincia"}), 400
        items = [
            x for x in datos["distritos"]
            if x["provincia_ubigeo"] == provincia
        ]
        distritos_mapa = items

    return jsonify({
        "nivel": nivel,
        "elementos": items,
        "distritos": distritos_mapa,
        "total_vinculado": datos["total_vinculado"],
        "sin_ubicacion": datos["sin_ubicacion"],
        "sin_ubigeo": datos["sin_ubigeo"]
    })



if __name__ == "__main__":
    print("SISTEMA DE MATRIZ DGAAM")
    print("Base de datos:", DB)
    print("Servidor local: http://127.0.0.1:8080")
    serve(app, host="127.0.0.1", port=8080, threads=8)
