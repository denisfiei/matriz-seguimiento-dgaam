
import csv
import json
import re
import sqlite3
import subprocess
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "database" / "matriz_dgaam.db"
EVENTOS = ROOT / "datos" / "sincronizacion_google_sheets" / "eventos_capturados.jsonl"
SALIDA = ROOT / "datos" / "sincronizacion_google_sheets"
URL = "https://script.google.com/macros/s/AKfycbzWhwH4uFzeTjmtDXsHOICWOLGiGZ5Np7JmPJXfIEGBn-sI4wCfwIcHlZida6MGM2I0/exec"

IDX_EXP, IDX_TIPO_DOC, IDX_TIPO = 2, 3, 4
IDX_DOC, IDX_INF, IDX_VUF = 5, 6, 8
IDX_ADMIN, IDX_RUC = 9, 10

HOJAS = ("2do 3O/S", "MABEL")
CONCILIACION_COMPLETA = True


def limpiar(v):
    if v is None:
        return ""
    s = str(v).replace("\u00a0", " ").replace("\u200b", "").strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def norm(v):
    s = unicodedata.normalize("NFD", limpiar(v).upper())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.split())


def clave(v):
    return re.sub(r"[^A-Z0-9]", "", norm(v))


def digitos(v):
    return re.sub(r"\D", "", limpiar(v))


def obtener(fila, i):
    return limpiar(fila[i]) if i < len(fila) else ""


def expedientes(v):
    encontrados = re.findall(
        r"I\s*-\s*\d+\s*-\s*\d{4}|\b\d{7,8}\b",
        limpiar(v).upper()
    )
    return {re.sub(r"\s+", "", x) for x in encontrados}


def vufs(v):
    s = limpiar(v).upper()

    if not s or s in ("-", "--", "---", "N/A", "NA"):
        return []

    # Extrae códigos numéricos y comprueba que no quede texto ajeno.
    partes = re.findall(r"\d{1,8}", s)
    residuo = re.sub(r"\d{1,8}", "", s)
    residuo = re.sub(r"[\s/,_;|&+\-Y]", "", residuo)

    if not partes or residuo:
        return []

    return list(dict.fromkeys(x.zfill(8) for x in partes))


def dividir_lista(v, campo):
    s = limpiar(v)

    if not s or s in ("-", "--", "---", "N/A", "NA"):
        return []

    if campo == "ruc":
        partes = re.split(r"\s+Y\s+|[_/;,|]+", s, flags=re.I)
        return [digitos(x) for x in partes if digitos(x)]

    if campo == "administrado":
        partes = re.split(r"\s+Y\s+", s, flags=re.I)
        return [
            x.strip(" ,;\n\t")
            for x in partes
            if x.strip(" ,;\n\t")
        ]

    return [s]



def datos_por_vuf(lista_vufs, admin_raw, ruc_raw):
    admins = dividir_lista(admin_raw, "administrado")
    rucs = dividir_lista(ruc_raw, "ruc")

    salida = []

    for i, vuf in enumerate(lista_vufs):

        if len(lista_vufs) == 1:
            # Una sola unidad VUF: conservar íntegro el texto original.
            admin = limpiar(admin_raw)
            ruc = rucs[0] if len(rucs) == 1 else ""

            ambiguo = False

        else:
            if len(admins) == 1:
                admin = admins[0]
            elif len(admins) == len(lista_vufs):
                admin = admins[i]
            else:
                admin = ""

            if len(rucs) == 1:
                ruc = rucs[0]
            elif len(rucs) == len(lista_vufs):
                ruc = rucs[i]
            else:
                ruc = ""

            ambiguo = (
                (len(admins) > 1 and len(admins) != len(lista_vufs))
                or
                (len(rucs) > 1 and len(rucs) != len(lista_vufs))
            )

            # Varias líneas con cargos y entidades, sin RUC:
            # no asumir que un mismo titular corresponde a ambos VUF.
            texto = norm(admin_raw)

            tiene_representacion = any(
                x in texto
                for x in (
                    "GERENTE GENERAL",
                    "REPRESENTANTE LEGAL",
                    "REPRESENTANTE DE"
                )
            )

            if (
                len(lista_vufs) > 1
                and not rucs
                and tiene_representacion
            ):
                ambiguo = True

        salida.append((vuf, admin, ruc, ambiguo))

    return salida



def anio(exps):
    for e in sorted(exps):
        m = re.search(r"I-\d+-(\d{4})", e)
        if m:
            return m.group(1)
    return "2026"


def numero_rd(numero, exps):
    n = limpiar(numero)

    if not n:
        return ""

    if "MINEM" in n.upper():
        return n

    return f"{n.zfill(5)}-{anio(exps)}-MINEM/DGAAM"


def numero_informe_rd(numero, exps):
    n = limpiar(numero)

    if not n:
        return ""

    if "MINEM" in n.upper():
        return n

    a = anio(exps)

    return f"{n.zfill(5)}-{a}-{a}/MINEM-DGAAM-DEAM-DGAM"



def clave_correlativo(valor):
    """Normaliza correlativos: 3172 y 03172 son equivalentes."""
    m = re.search(r"\d+", limpiar(valor))
    if not m:
        return ""
    return "NUM" + str(int(m.group(0)))


def valores_numero_documento(tipo, numero, exps):
    if not numero or numero in ("-", "--", "---"):
        return set()

    out = {clave(numero)}

    if norm(tipo) == "RD":
        correlativo = clave_correlativo(numero)
        if correlativo:
            out.add(correlativo)

        if numero.isdigit():
            out.add(clave(numero_rd(numero, exps)))

    return {x for x in out if x}



def valores_numero_informe(tipo, numero, exps):
    if not numero or numero in ("-", "--", "---"):
        return set()

    out = {clave(numero)}

    if norm(tipo) == "RD":
        correlativo = clave_correlativo(numero)
        if correlativo:
            out.add(correlativo)

        if numero.isdigit():
            out.add(clave(numero_informe_rd(numero, exps)))

    return {x for x in out if x}


def token_sheets():
    comando = (
        "$c=(Get-Content -Raw -LiteralPath '.\\config\\sheets_token.dpapi').Trim(); "
        "$s=ConvertTo-SecureString $c; "
        "[Console]::Out.Write([System.Net.NetworkCredential]::new('', $s).Password)"
    )

    p = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            comando
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )

    if p.returncode != 0:
        raise RuntimeError(
            "No se pudo descifrar el token DPAPI: " + p.stderr.strip()
        )

    token = p.stdout.strip()

    if not token:
        raise RuntimeError("El token DPAPI está vacío.")

    return token


def leer_sheets():
    url = URL + "?" + urlencode({
        "token": token_sheets(),
        "modo": "filas"
    })

    req = Request(
        url,
        headers={"User-Agent": "Matriz-DGAAM-Clasificador/3.0"}
    )

    with urlopen(req, timeout=120) as r:
        datos = json.loads(r.read().decode("utf-8-sig"))

    if not datos.get("ok"):
        raise RuntimeError(
            "Google Sheets respondió: " + str(datos.get("error"))
        )

    return datos


def leer_eventos():
    if not EVENTOS.exists():
        return []

    salida = []

    for linea in EVENTOS.read_text(encoding="utf-8").splitlines():
        if linea.strip():
            try:
                salida.append(json.loads(linea))
            except json.JSONDecodeError:
                continue

    return salida


def obtener_afectados(eventos):
    afectados = defaultdict(list)

    for item in eventos:
        ev = item.get("evento", {})
        hoja = ev.get("hoja", "")

        if hoja not in HOJAS:
            continue

        ini = int(ev.get("fila_inicial") or ev.get("id_fila") or 0)
        fin = int(ev.get("fila_final") or ini)

        eid = str(
            item.get("id_evento")
            or ev.get("id")
            or ""
        )

        for n in range(ini, fin + 1):
            if n > 0:
                afectados[(hoja, n)].append(eid)

    return afectados


def cargar_registros():
    con = sqlite3.connect(
        f"file:{DB.resolve().as_posix()}?mode=ro",
        uri=True
    )

    con.row_factory = sqlite3.Row

    try:
        return con.execute("""
            SELECT
                id,
                solicitud_numero,
                expediente,
                numero_documento,
                numero_resolucion_directoral,
                numero_informe,
                administrado,
                ruc,
                tipo_documento
            FROM registros
        """).fetchall()

    finally:
        con.close()




def buscar_documentales(tipo_doc, num_doc, num_inf, exps, registros):
    """
    Busca por tipo y n?mero documental.
    Compara correlativos sin asumir que el a?o del expediente
    sea el a?o de la resoluci?n o del informe.
    El informe solo se compara contra numero_informe.
    """

    doc_keys = valores_numero_documento(tipo_doc, num_doc, exps)
    inf_keys = valores_numero_informe(tipo_doc, num_inf, exps)

    candidatos_doc = set()
    candidatos_inf = set()
    informes_vacios = set()

    for reg in registros:
        if norm(tipo_doc) != norm(reg["tipo_documento"]):
            continue

        db_doc = {
            clave(reg["numero_documento"]),
            clave(reg["numero_resolucion_directoral"])
        } - {""}

        db_inf = {
            clave(reg["numero_informe"])
        } - {""}

        if norm(tipo_doc) == "RD":
            correlativo_doc = (
                clave_correlativo(reg["numero_resolucion_directoral"])
                or clave_correlativo(reg["numero_documento"])
            )
            correlativo_inf = clave_correlativo(reg["numero_informe"])

            if correlativo_doc:
                db_doc.add(correlativo_doc)

            if correlativo_inf:
                db_inf.add(correlativo_inf)

        if doc_keys and doc_keys & db_doc:
            candidatos_doc.add(reg["id"])
            if not db_inf:
                informes_vacios.add(reg["id"])

        if inf_keys and inf_keys & db_inf:
            candidatos_inf.add(reg["id"])

    if candidatos_doc:
        if not inf_keys:
            return candidatos_doc, False

        compatibles = (
            candidatos_doc & candidatos_inf
        ) | (
            candidatos_doc & informes_vacios
        )

        if compatibles:
            return compatibles, False

        return candidatos_doc | candidatos_inf, True

    if candidatos_inf:
        return candidatos_inf, False

    return set(), False


def elegir_por_identidad(ids, sheet, mapa):
    """
    Individualiza por VUF, después RUC y expediente.
    No selecciona un registro por nombre solamente.
    """

    candidatos = [
        mapa[i]
        for i in sorted(ids)
    ]

    vuf = sheet["vuf"]

    por_vuf = [
        r for r in candidatos
        if limpiar(r["solicitud_numero"]).zfill(8) == vuf
    ]

    if por_vuf:
        candidatos = por_vuf

    ruc = digitos(sheet["ruc"])

    if len(candidatos) > 1 and ruc:
        por_ruc = [
            r for r in candidatos
            if digitos(r["ruc"]) == ruc
        ]

        if por_ruc:
            candidatos = por_ruc

    exps = sheet["expedientes"]

    if len(candidatos) > 1 and exps:
        por_exp = [
            r for r in candidatos
            if expedientes(r["expediente"]) & exps
        ]

        if por_exp:
            candidatos = por_exp

    return candidatos



def conflictos_identidad(sheet, reg):
    conflictos = []

    svuf = sheet["vuf"]
    dvuf = limpiar(reg["solicitud_numero"])

    if svuf and dvuf and svuf != dvuf.zfill(8):
        conflictos.append("VUF diferente")

    sexp = sheet["expedientes"]
    dexp = expedientes(reg["expediente"])

    if sexp and dexp and not (sexp & dexp):
        conflictos.append("expediente diferente")

    sruc = digitos(sheet["ruc"])
    druc = digitos(reg["ruc"])

    if sruc and druc and sruc != druc:
        conflictos.append("RUC diferente")

    return conflictos



def clasificar_unidad(
    base,
    vuf,
    admin,
    ruc,
    ambiguo,
    registros,
    mapa
):
    exps = expedientes(base["expediente"])

    fila = {
        **base,
        "administrado": admin,
        "ruc": ruc,
        "vuf_normalizado": vuf,
        "ids_sqlite": ""
    }

    if ambiguo:
        return {
            **fila,
            "clasificacion": "REVISAR",
            "motivo": (
                "No se puede emparejar inequívocamente "
                "VUF, administrado y RUC"
            )
        }

    if not vuf:
        return {
            **fila,
            "clasificacion": "REVISAR",
            "motivo": "Fila sin VUF verificable"
        }

    ids, conflicto_cruce = buscar_documentales(
        base["tipo_documento"],
        base["numero_documento"],
        base["numero_informe"],
        exps,
        registros
    )

    if conflicto_cruce:
        return {
            **fila,
            "clasificacion": "REVISAR",
            "motivo": (
                "El número de documento y el número de informe "
                "apuntan a registros distintos"
            ),
            "ids_sqlite": "|".join(
                str(x) for x in sorted(ids)
            )
        }

    if ids:

        candidatos = elegir_por_identidad(
            ids,
            {
                "vuf": vuf,
                "ruc": ruc,
                "expedientes": exps
            },
            mapa
        )

        
        if len(candidatos) == 1:

            reg = candidatos[0]

            conflictos = conflictos_identidad(
                {
                    "vuf": vuf,
                    "ruc": ruc,
                    "administrado": admin,
                    "expedientes": exps
                },
                reg
            )

            if conflictos:
                return {
                    **fila,
                    "clasificacion": "REVISAR",
                    "motivo": (
                        "Coincidencia documental con discrepancias: "
                        + "; ".join(conflictos)
                    ),
                    "ids_sqlite": str(reg["id"])
                }

            nombre_db = norm(reg["administrado"])
            nombre_sheet = norm(admin)

            observacion_nombre = ""

            if (
                nombre_db
                and nombre_sheet
                and nombre_db != nombre_sheet
            ):
                observacion_nombre = (
                    "; denominación diferente: conservar ambos valores "
                    "y validar, sin sobrescribir"
                )

            return {
                **fila,
                "clasificacion": "COMPLETAR",
                "motivo": (
                    "Coincidencia documental e identidad individual "
                    "verificadas; revisar solo campos faltantes"
                    + observacion_nombre
                ),
                "ids_sqlite": str(reg["id"])
            }


        return {
            **fila,
            "clasificacion": "REVISAR",
            "motivo": (
                "Persisten varios registros candidatos después "
                "de comparar VUF, RUC y expediente"
            ),
            "ids_sqlite": "|".join(
                str(r["id"]) for r in candidatos
            )
        }

    if (
        base["tipo_documento"]
        and base["numero_documento"]
        and base["numero_documento"] not in ("-", "--", "---")
    ):
        return {
            **fila,
            "clasificacion": "NUEVO",
            "motivo": (
                "No existe coincidencia documental del mismo tipo "
                "y número/informe para este VUF"
            )
        }

    return {
        **fila,
        "clasificacion": "REVISAR",
        "motivo": (
            "Faltan tipo o número de documento para decidir "
            "si es una actuación nueva"
        )
    }


def clasificar_fila(
    hoja,
    numero_fila,
    eventos,
    valores,
    registros,
    mapa
):
    exp_original = obtener(valores, IDX_EXP)
    tipo_doc = obtener(valores, IDX_TIPO_DOC)
    tipo_act = obtener(valores, IDX_TIPO)
    num_doc = obtener(valores, IDX_DOC)
    num_inf = obtener(valores, IDX_INF)
    vuf_original = obtener(valores, IDX_VUF)
    admin_raw = obtener(valores, IDX_ADMIN)
    ruc_raw = obtener(valores, IDX_RUC)

    base = {
        "hoja": hoja,
        "fila": numero_fila,
        "eventos": "|".join(dict.fromkeys(eventos)),
        "vuf_original": vuf_original,
        "expediente": exp_original,
        "tipo_documento": tipo_doc,
        "tipo_actuacion": tipo_act,  # Compatibilidad con reportes anteriores
        "decision_administrativa": tipo_act,
        "numero_documento": num_doc,
        "numero_informe": num_inf,
        "administrado": admin_raw,
        "ruc": ruc_raw
    }

    # Solo se consideran documentos RD y AD.
    # Los dem?s tipos, incluidos los vac?os, se ignoran.
    if str(tipo_doc or "").replace("\u00a0", " ").strip().upper() not in {"RD", "AD"}:
        return [{
            **base,
            "clasificacion": "IGNORAR_TIPO_NO_PERMITIDO",
            "motivo": "Tipo documental fuera del alcance: solo RD y AD",
            "vuf_normalizado": "",
            "ids_sqlite": ""
        }]

    if norm(tipo_doc).startswith("MEMO"):
        return [{
            **base,
            "clasificacion": "EXCLUIR_MEMO",
            "motivo": "Memos excluidos del alcance de la matriz",
            "vuf_normalizado": "",
            "ids_sqlite": ""
        }]

    if not any(limpiar(x) for x in valores) or not any(
        (
            exp_original,
            tipo_doc,
            num_doc,
            num_inf,
            vuf_original,
            admin_raw,
            ruc_raw
        )
    ):
        return [{
            **base,
            "clasificacion": "EXCLUIR",
            "motivo": "Fila vacía o sin identificadores documentales",
            "vuf_normalizado": "",
            "ids_sqlite": ""
        }]

    lista_vufs = vufs(vuf_original)

    if not lista_vufs:
        return [{
            **base,
            "clasificacion": "REVISAR",
            "motivo": (
                "Fila sin VUF verificable; "
                "no se infiere desde otros campos"
            ),
            "vuf_normalizado": "",
            "ids_sqlite": ""
        }]

    unidades = datos_por_vuf(
        lista_vufs,
        admin_raw,
        ruc_raw
    )

    resultados = []

    for vuf, admin, ruc, ambiguo in unidades:
        resultados.append(
            clasificar_unidad(
                base,
                vuf,
                admin,
                ruc,
                ambiguo,
                registros,
                mapa
            )
        )

    return resultados


def main():
    if not DB.exists():
        raise RuntimeError(f"No existe la base SQLite: {DB}")

    eventos = leer_eventos()
    afectados = obtener_afectados(eventos)

    datos = leer_sheets()
    registros = cargar_registros()

    mapa = {
        r["id"]: r
        for r in registros
    }

    salida = []
    filas_revisadas = 0

    for hoja in HOJAS:

        info = datos.get("hojas", {}).get(hoja, {})

        if info.get("error"):
            raise RuntimeError(
                f"Error consultando pestaña {hoja}: {info['error']}"
            )

        for f in info.get("filas", []):

            numero_fila = int(f.get("fila", 0))

            if numero_fila <= 1:
                continue

            if (
                not CONCILIACION_COMPLETA
                and (hoja, numero_fila) not in afectados
            ):
                continue

            filas_revisadas += 1

            salida.extend(
                clasificar_fila(
                    hoja,
                    numero_fila,
                    afectados.get((hoja, numero_fila), []),
                    f.get("valores", []),
                    registros,
                    mapa
                )
            )

    SALIDA.mkdir(parents=True, exist_ok=True)

    marca = datetime.now().strftime("%Y%m%d_%H%M%S")

    archivo = SALIDA / f"reporte_clasificacion_{marca}.csv"

    campos = [
        "hoja",
        "fila",
        "eventos",
        "clasificacion",
        "motivo",
        "vuf_original",
        "vuf_normalizado",
        "expediente",
        "tipo_documento",
        "tipo_actuacion",
        "decision_administrativa",
        "numero_documento",
        "numero_informe",
        "administrado",
        "ruc",
        "ids_sqlite"
    ]

    with archivo.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(salida)

    print("\n===== CONCILIACIÓN GENERADA =====")
    print("Eventos archivados:", len(eventos))
    print("Filas afectadas por eventos:", len(afectados))
    print("Filas actuales revisadas:", filas_revisadas)
    print("Unidades VUF clasificadas:", len(salida))

    for estado in (
        "COMPLETAR",
        "NUEVO",
        "REVISAR",
        "EXCLUIR",
        "EXCLUIR_MEMO"
    ):
        print(
            f"{estado}: "
            f"{sum(1 for x in salida if x['clasificacion'] == estado)}"
        )

    print("CSV:", archivo)
    print(
        "SQLite consultada en SOLO LECTURA. "
        "No se insertó ni modificó ningún registro."
    )


if __name__ == "__main__":
    main()
