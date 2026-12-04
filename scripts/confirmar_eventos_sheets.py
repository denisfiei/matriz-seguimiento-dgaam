import csv
import json
import re
import subprocess
import urllib.request
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
URL = (
    "https://script.google.com/macros/s/"
    "AKfycbzWhwH4uFzeTjmtDXsHOICWOLGiGZ5Np7JmPJXfIEGBn-sI4wCfwIcHlZida6MGM2I0/exec"
)

DIR = ROOT / "datos" / "sincronizacion_google_sheets"
EVENTOS = DIR / "eventos_capturados.jsonl"
INTENTADOS = DIR / "eventos_intentados.jsonl"
UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def ultimo(patron):
    archivos = list(DIR.glob(patron))
    if not archivos:
        raise RuntimeError(f"No se encontró {patron}")
    return max(archivos, key=lambda p: p.stat().st_mtime)


def tokens_evento(valor):
    return {x.strip() for x in str(valor or "").split("|") if x.strip()}


def valores_vacios(evento):
    try:
        datos = json.loads(evento.get("valores_nuevos") or "{}")
    except Exception:
        return False

    valores = datos.get("valores")
    if not isinstance(valores, list) or not valores:
        return False

    elementos = []

    def recorrer(x):
        if isinstance(x, list):
            for y in x:
                recorrer(y)
        else:
            elementos.append(str(x or "").strip())

    recorrer(valores)
    return bool(elementos) and all(not x for x in elementos)


def filas_del_rango(evento):
    inicio = int(evento.get("fila_inicial") or 0)
    fin = int(evento.get("fila_final") or inicio)
    return inicio, fin


def obtener_token():
    comando = (
        "$ErrorActionPreference='Stop'; "
        "$p=Join-Path (Get-Location) 'config\\sheets_token.dpapi'; "
        "$c=(Get-Content -Raw -LiteralPath $p).Trim(); "
        "$s=ConvertTo-SecureString $c; "
        "[Console]::Out.Write("
        "[System.Net.NetworkCredential]::new('', $s).Password)"
    )

    resultado = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive",
         "-Command", comando],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )

    if resultado.returncode != 0 or not resultado.stdout.strip():
        raise RuntimeError("No se pudo recuperar el token DPAPI.")

    return resultado.stdout.strip()


def cargar_intentados():
    ids = set()

    if not INTENTADOS.exists():
        return ids

    with INTENTADOS.open(encoding="utf-8-sig") as f:
        for linea in f:
            if not linea.strip():
                continue
            try:
                registro = json.loads(linea)
                identificador = str(registro.get("id", "")).strip()
                if identificador:
                    ids.add(identificador)
            except (json.JSONDecodeError, AttributeError):
                continue

    return ids


def cargar_eventos_nuevos(intentados):
    eventos = {}

    if not EVENTOS.exists():
        raise RuntimeError("No existe el archivo de eventos capturados.")

    with EVENTOS.open(encoding="utf-8-sig") as f:
        for linea in f:
            if not linea.strip():
                continue

            registro = json.loads(linea)
            eid = str(registro.get("id_evento", "")).strip()

            # Solo UUID nuevos. Se excluyen IDs numéricos históricos.
            if not UUID_RE.fullmatch(eid) or eid in intentados:
                continue

            evento = registro.get("evento") or {}
            eventos[eid] = evento

    return eventos


def clasificar_eventos(eventos, reporte):
    with reporte.open(encoding="utf-8-sig", newline="") as f:
        clasificaciones = list(csv.DictReader(f))

    por_evento = {}
    for fila in clasificaciones:
        for identificador in tokens_evento(fila.get("eventos")):
            por_evento.setdefault(identificador, []).append(fila)

    resultados = []

    for eid, evento in eventos.items():
        aliases = {eid, str(evento.get("id", "")).strip()}
        aliases.discard("")

        vinculadas = []
        for alias in aliases:
            vinculadas.extend(por_evento.get(alias, []))

        unicas = {}
        for fila in vinculadas:
            clave = (fila.get("hoja"), fila.get("fila"))
            unicas[clave] = fila
        vinculadas = list(unicas.values())

        if not vinculadas:
            inicio, fin = filas_del_rango(evento)
            hoja = str(evento.get("hoja", "")).strip()
            vinculadas = [
                fila for fila in clasificaciones
                if fila.get("hoja") == hoja
                and str(fila.get("fila", "")).isdigit()
                and inicio <= int(fila["fila"]) <= fin
            ]

        if vinculadas:
            estados = {
                str(f.get("clasificacion", "")).strip()
                for f in vinculadas
            }
            ids = sorted({
                x.strip()
                for fila in vinculadas
                for x in str(fila.get("ids_sqlite", "")).split("|")
                if x.strip()
            })

            if "REVISAR" in estados or not estados.issubset({
                "COMPLETAR", "NUEVO", "EXCLUIR", "EXCLUIR_MEMO"
            }):
                estado = "REVISAR"
                detalle = "El rango contiene filas que requieren revisión."
            else:
                estado = "PROCESADO"
                detalle = "Filas conciliadas con SQLite o excluidas según reglas."

        elif valores_vacios(evento):
            estado = "PROCESADO"
            ids = []
            detalle = "Rango vaciado; filas vacías excluidas de la matriz."

        else:
            estado = "REVISAR"
            ids = []
            detalle = "No se encontró correspondencia verificable en el reporte."

        resultados.append({
            "id": eid,
            "estado": estado,
            "resultado": detalle,
            "sqlite_ids": ids
        })

    return resultados


def main():
    DIR.mkdir(parents=True, exist_ok=True)

    intentados = cargar_intentados()
    eventos = cargar_eventos_nuevos(intentados)

    if not eventos:
        print("No hay eventos UUID nuevos para confirmar.")
        print("No se realizó ningún envío a Google Sheets.")
        return 0

    reporte = ultimo("reporte_clasificacion_*.csv")
    resultados = clasificar_eventos(eventos, reporte)

    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    salida = DIR / f"resultado_confirmacion_eventos_{marca}.csv"

    with salida.open("w", newline="", encoding="utf-8-sig") as f:
        escritor = csv.DictWriter(
            f, fieldnames=["id", "estado", "resultado", "sqlite_ids"]
        )
        escritor.writeheader()
        for resultado in resultados:
            escritor.writerow({
                **resultado,
                "sqlite_ids": ",".join(resultado["sqlite_ids"])
            })

    conteo = {}
    for resultado in resultados:
        estado = resultado["estado"]
        conteo[estado] = conteo.get(estado, 0) + 1

    print("===== EVENTOS NUEVOS PREPARADOS =====")
    print("UUID nuevos:", len(resultados))
    for estado, cantidad in sorted(conteo.items()):
        print(f"{estado}: {cantidad}")
    print("Reporte local:", salida)

    token = obtener_token()
    payload = json.dumps(
        {"token": token, "resultados": resultados},
        ensure_ascii=False
    ).encode("utf-8")

    solicitud = urllib.request.Request(
        URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(solicitud, timeout=90) as respuesta:
        cuerpo = respuesta.read().decode("utf-8")

    respuesta_json = json.loads(cuerpo)

    print("\n===== RESPUESTA GOOGLE SHEETS =====")
    print(json.dumps(respuesta_json, ensure_ascii=False, indent=2))

    if not respuesta_json.get("ok"):
        raise RuntimeError("Google Sheets no confirmó la actualización.")

    # Se registran los IDs enviados tras recibir respuesta válida.
    # No se reenvían automáticamente en el siguiente ciclo.
    fecha = datetime.now().astimezone().isoformat(timespec="seconds")

    with INTENTADOS.open("a", encoding="utf-8") as f:
        for resultado in resultados:
            registro = {
                "id": resultado["id"],
                "fecha": fecha,
                "origen": "confirmacion_automatica",
                "estado": resultado["estado"],
                "respuesta_actualizados": respuesta_json.get("actualizados"),
                "respuesta_no_encontrados": respuesta_json.get("no_encontrados"),
            }
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")

    print("\nConfirmación terminada.")
    print("Eventos enviados:", len(resultados))
    print("Actualizados:", respuesta_json.get("actualizados", 0))
    print("No encontrados:", respuesta_json.get("no_encontrados", 0))
    print("Registro de intentos actualizado:", INTENTADOS)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
