import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
import subprocess
from collections import defaultdict

URL = "https://script.google.com/macros/s/AKfycbzWhwH4uFzeTjmtDXsHOICWOLGiGZ5Np7JmPJXfIEGBn-sI4wCfwIcHlZida6MGM2I0/exec"
DB = Path("database/matriz_dgaam.db")

# Posiciones confirmadas de las columnas de Google Sheets.
IDX_EXP = 2
IDX_TIPO_DOC = 3
IDX_TIPO = 4
IDX_DOC = 5
IDX_INF = 6
IDX_VUF = 8
IDX_ADMIN = 9
IDX_RUC = 10


def limpiar(valor):
    if valor is None:
        return ""
    texto = str(valor).replace("\u00a0", " ").replace("\u200b", "").strip()
    if texto.endswith(".0") and texto[:-2].isdigit():
        texto = texto[:-2]
    return texto


def normalizar_texto(valor):
    texto = unicodedata.normalize("NFD", limpiar(valor).upper())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return " ".join(texto.split())


def normalizar_vuf(valor):
    texto = limpiar(valor).upper()
    if texto in ("", "--", "-", "N/A", "NA"):
        return ""
    if not texto.isdigit() or len(texto) > 8:
        return None
    return texto.zfill(8)


def extraer_vufs(valor):
    texto = limpiar(valor).upper()
    if not texto or texto in ("--", "-"):
        return []

    partes = re.split(r"(?:\s+|[/,_;]|\bY\b)+", texto.strip())
    if len(partes) > 1 and all(re.fullmatch(r"\d{1,8}", p) for p in partes):
        return [p.zfill(8) for p in partes]

    vuf = normalizar_vuf(texto)
    if vuf:
        return [vuf]
    return []


def extraer_expedientes(valor):
    texto = limpiar(valor).upper()
    encontrados = re.findall(
        r"I\s*-\s*\d+\s*-\s*\d{4}|\b\d{7,8}\b",
        texto
    )
    resultado = []
    for item in encontrados:
        item = re.sub(r"\s+", "", item)
        if item not in resultado:
            resultado.append(item)
    return resultado


def normalizar_documento(valor):
    return re.sub(r"[^A-Z0-9]", "", normalizar_texto(valor))


def obtener(valores, indice):
    if indice >= len(valores):
        return ""
    return limpiar(valores[indice])


def anio_expedientes(expedientes):
    for expediente in expedientes:
        match = re.search(r"I-\d+-(\d{4})", expediente)
        if match:
            return match.group(1)
    return "2026"


def documento_rd(numero, expedientes):
    numero = limpiar(numero)
    if not numero.isdigit():
        return ""
    return f"{numero.zfill(5)}-{anio_expedientes(expedientes)}-MINEM/DGAAM"


def informe_rd(numero, expedientes):
    numero = limpiar(numero)
    if not numero.isdigit():
        return ""
    anio = anio_expedientes(expedientes)
    return f"{numero.zfill(5)}-{anio}-{anio}/MINEM-DGAAM-DEAM-DGAM"


def main():
    print("=" * 80)
    print("DIAGNOSTICO DOCUMENTAL GOOGLE SHEETS - SQLITE")
    print("=" * 80)

    if not DB.exists():
        print("ERROR: No existe la base:", DB.resolve())
        return

    comando = r"$c=(Get-Content -Raw -LiteralPath '.\config\sheets_token.dpapi').Trim(); $s=ConvertTo-SecureString $c; [Console]::Out.Write([System.Net.NetworkCredential]::new('', $s).Password)"
    resultado_token = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", comando],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        check=True
    )
    token = resultado_token.stdout.strip()
    if not token:
        print("ERROR: Token vacio.")
        return

    url = URL + "?" + urlencode({"token": token, "modo": "filas"})

    try:
        solicitud = Request(
            url,
            headers={"User-Agent": "Matriz-DGAAM-Diagnostico/2.0"}
        )
        with urlopen(solicitud, timeout=120) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))
    except Exception as error:
        print("ERROR consultando Google Sheets:", error)
        return

    if not datos.get("ok"):
        print("ERROR de Google Sheets:", datos.get("error"))
        return

    ruta = DB.resolve().as_posix()
    conexion = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    conexion.row_factory = sqlite3.Row

    try:
        registros = conexion.execute("""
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
        conexion.close()

    por_vuf = defaultdict(list)
    por_expediente = defaultdict(list)
    por_documento = defaultdict(list)
    por_informe = defaultdict(list)

    for reg in registros:
        vuf = normalizar_vuf(reg["solicitud_numero"])
        if vuf:
            por_vuf[vuf].append(reg)

        for exp in extraer_expedientes(reg["expediente"]):
            por_expediente[exp].append(reg)

        for campo in ("numero_documento", "numero_resolucion_directoral"):
            clave = normalizar_documento(reg[campo])
            if clave:
                por_documento[clave].append(reg)

        clave_inf = normalizar_documento(reg["numero_informe"])
        if clave_inf:
            por_informe[clave_inf].append(reg)

    print("\nRegistros SQLite analizados:", len(registros))
    print("Fecha Sheets:", datos.get("fecha_consulta"))

    total = defaultdict(int)

    for hoja_nombre in ("2do 3O/S", "MABEL"):
        hoja = datos.get("hojas", {}).get(hoja_nombre, {})
        if hoja.get("error"):
            print(f"\nERROR EN {hoja_nombre}: {hoja['error']}")
            continue

        filas = hoja.get("filas", [])
        print("\n" + "=" * 100)
        print("PESTAÑA:", hoja_nombre, "| FILAS:", len(filas))
        print("=" * 100)

        for fila in filas:
            valores = fila.get("valores", [])

            if not any(limpiar(v) for v in valores):
                continue

            expediente_original = obtener(valores, IDX_EXP)
            tipo_doc = normalizar_texto(obtener(valores, IDX_TIPO_DOC))
            tipo_actuacion = normalizar_texto(obtener(valores, IDX_TIPO))
            numero_doc = obtener(valores, IDX_DOC)
            numero_inf = obtener(valores, IDX_INF)
            vuf_original = obtener(valores, IDX_VUF)
            admin = obtener(valores, IDX_ADMIN)
            ruc = obtener(valores, IDX_RUC)

            expedientes = extraer_expedientes(expediente_original)
            vufs = extraer_vufs(vuf_original)

            # La fila sin VUF se examina una vez.
            unidades = vufs if vufs else [""]

            for vuf in unidades:
                candidatos = {}
                razones = defaultdict(set)

                def agregar(lista, razon):
                    for reg in lista:
                        candidatos[reg["id"]] = reg
                        razones[reg["id"]].add(razon)

                if vuf:
                    agregar(por_vuf.get(vuf, []), "VUF")

                for exp in expedientes:
                    agregar(por_expediente.get(exp, []), "EXPEDIENTE")

                # Correspondencia institucional comprobada para RD.
                if tipo_doc == "RD" and numero_doc.isdigit():
                    esperado = documento_rd(numero_doc, expedientes)
                    clave = normalizar_documento(esperado)
                    if clave:
                        agregar(por_documento.get(clave, []), "NUMERO_RD")

                if tipo_doc == "RD" and numero_inf.isdigit():
                    esperado_inf = informe_rd(numero_inf, expedientes)
                    clave_inf = normalizar_documento(esperado_inf)
                    if clave_inf:
                        agregar(por_informe.get(clave_inf, []), "NUMERO_INFORME")

                # RUC solo aporta contraste; nunca une registros por sí solo.
                ruc_limpio = re.sub(r"\D", "", ruc)
                if ruc_limpio and ruc_limpio not in ("", "0"):
                    for reg in registros:
                        ruc_db = re.sub(r"\D", "", limpiar(reg["ruc"]))
                        if ruc_db == ruc_limpio:
                            if reg["id"] in candidatos:
                                razones[reg["id"]].add("RUC")

                print(f"\nSHEETS {hoja_nombre} | fila {fila.get('fila')}"
                      f"{' | VUF ' + vuf if vuf else ' | SIN VUF'}")
                print(
                    f"  Expediente={expediente_original!r} | "
                    f"Tipo documento={tipo_doc!r} | "
                    f"Tipo actuacion={tipo_actuacion!r}"
                )
                print(
                    f"  Documento={numero_doc!r} | Informe={numero_inf!r} | "
                    f"VUF original={vuf_original!r}"
                )
                print(f"  Administrado={admin!r} | RUC={ruc!r}")

                if tipo_doc == "RD" and numero_doc.isdigit():
                    print("  RD esperada:", documento_rd(numero_doc, expedientes))
                if tipo_doc == "RD" and numero_inf.isdigit():
                    print("  Informe esperado:", informe_rd(numero_inf, expedientes))

                if not candidatos:
                    print("  RESULTADO: SIN CANDIDATOS DOCUMENTALES; REVISAR")
                    total["sin_candidatos"] += 1
                    continue

                ordenados = sorted(
                    candidatos.values(),
                    key=lambda reg: (
                        "NUMERO_RD" in razones[reg["id"]]
                        or "NUMERO_INFORME" in razones[reg["id"]],
                        "EXPEDIENTE" in razones[reg["id"]],
                        "VUF" in razones[reg["id"]]
                    ),
                    reverse=True
                )

                print("  CANDIDATOS SQLITE:", len(ordenados))

                for reg in ordenados[:12]:
                    motivos = ",".join(sorted(razones[reg["id"]]))
                    nombre_db = limpiar(reg["administrado"])
                    ruc_db = limpiar(reg["ruc"])

                    print(
                        f"    id={reg['id']} | coincidencias={motivos} | "
                        f"tipo={reg['tipo_documento']!r}"
                    )
                    print(
                        f"      DOC={reg['numero_documento']!r} | "
                        f"RD={reg['numero_resolucion_directoral']!r}"
                    )
                    print(
                        f"      EXP={reg['expediente']!r} | "
                        f"VUF={reg['solicitud_numero']!r} | "
                        f"INF={reg['numero_informe']!r}"
                    )
                    print(
                        f"      RUC={ruc_db!r} | ADMIN={nombre_db!r}"
                    )

                documentales = [
                    reg for reg in ordenados
                    if razones[reg["id"]] & {"NUMERO_RD", "NUMERO_INFORME"}
                ]
                por_exp = [
                    reg for reg in ordenados
                    if "EXPEDIENTE" in razones[reg["id"]]
                ]
                por_vuf_solo = [
                    reg for reg in ordenados
                    if "VUF" in razones[reg["id"]]
                ]

                if documentales:
                    print("  RESULTADO: COINCIDENCIA DOCUMENTAL; CONTRASTAR VUF Y ADMINISTRADOS")
                    total["coincidencia_documental"] += 1
                elif por_exp:
                    print("  RESULTADO: COINCIDENCIA POR EXPEDIENTE; REVISAR ACTUACION")
                    total["coincidencia_expediente"] += 1
                elif por_vuf_solo:
                    print("  RESULTADO: COINCIDENCIA POR VUF; REVISAR DOCUMENTO Y EXPEDIENTE")
                    total["coincidencia_vuf"] += 1
                else:
                    print("  RESULTADO: CANDIDATOS POR RUC; NO ES COINCIDENCIA AUTOMATICA")
                    total["solo_ruc"] += 1

                if len(vufs) > 1:
                    total["filas_con_vuf_multiple"] += 1

    print("\n" + "=" * 80)
    print("RESUMEN")
    print("=" * 80)
    for clave, cantidad in sorted(total.items()):
        print(f"{clave}: {cantidad}")

    print("\nNo se utilizan Asunto ni ACCION.")
    print("No se fusionan registros por expediente, VUF, RUC o administrado.")
    print("No se insertaron ni actualizaron registros.")
    print("SQLite se consulto en modo SOLO LECTURA.")
    print("No se modificaron Google Sheets ni la bitacora.")


if __name__ == "__main__":
    main()


