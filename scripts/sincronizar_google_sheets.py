import json
import hashlib
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.parse import urlencode

RAIZ = Path(__file__).resolve().parents[1]
URL_APPS_SCRIPT = (
    "https://script.google.com/macros/s/"
    "AKfycbzWhwH4uFzeTjmtDXsHOICWOLGiGZ5Np7JmPJXfIEGBn-sI4wCfwIcHlZida6MGM2I0/exec"
)

CARPETA = RAIZ / "datos" / "sincronizacion_google_sheets"
ARCHIVO_EVENTOS = CARPETA / "eventos_capturados.jsonl"
ARCHIVO_LOG = RAIZ / "logs" / "sincronizacion_google_sheets.log"
ARCHIVO_TOKEN = RAIZ / "config" / "sheets_token.dpapi"


def registrar_log(mensaje):
    ARCHIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
    fecha = datetime.now().astimezone().isoformat(timespec="seconds")
    with ARCHIVO_LOG.open("a", encoding="utf-8") as f:
        f.write(f"{fecha} | {mensaje}\n")


def obtener_token():
    if not ARCHIVO_TOKEN.exists():
        raise RuntimeError("No existe el archivo de token cifrado.")

    comando = (
        "$ErrorActionPreference='Stop'; "
        "$p=Join-Path (Get-Location) 'config\\sheets_token.dpapi'; "
        "$c=(Get-Content -Raw -LiteralPath $p).Trim(); "
        "$s=ConvertTo-SecureString $c; "
        "[Console]::Out.Write("
        "[System.Net.NetworkCredential]::new('', $s).Password)"
    )

    resultado = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            comando,
        ],
        cwd=str(RAIZ),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )

    if resultado.returncode != 0:
        raise RuntimeError("No se pudo descifrar el token con DPAPI.")

    token = resultado.stdout.strip()
    if not token:
        raise RuntimeError("El token descifrado está vacío.")

    return token


def identificador_evento(evento):
    identificador = evento.get("id")
    if identificador is not None and str(identificador).strip():
        return str(identificador).strip()

    contenido = json.dumps(
        evento, ensure_ascii=False, sort_keys=True
    )
    return hashlib.sha256(contenido.encode("utf-8")).hexdigest()


def cargar_ids_existentes():
    ids = set()

    if not ARCHIVO_EVENTOS.exists():
        return ids

    with ARCHIVO_EVENTOS.open("r", encoding="utf-8") as f:
        for linea in f:
            if not linea.strip():
                continue
            try:
                registro = json.loads(linea)
                ids.add(registro["id_evento"])
            except (json.JSONDecodeError, KeyError, TypeError):
                continue

    return ids


def consultar_eventos(token):
    url = URL_APPS_SCRIPT + "?" + urlencode({"token": token})
    solicitud = Request(
        url,
        headers={"User-Agent": "Matriz-DGAAM-Sync/2.0"},
    )

    with urlopen(solicitud, timeout=60) as respuesta:
        datos = json.loads(respuesta.read().decode("utf-8"))

    if not isinstance(datos, dict) or not datos.get("ok"):
        raise RuntimeError("La respuesta de Google Sheets no confirmó la consulta.")

    pendientes = datos.get("pendientes", [])
    if not isinstance(pendientes, list):
        raise RuntimeError("La respuesta de eventos pendientes no tiene el formato esperado.")

    return pendientes


def main():
    CARPETA.mkdir(parents=True, exist_ok=True)

    try:
        token = obtener_token()
        eventos = consultar_eventos(token)

        ids_existentes = cargar_ids_existentes()
        nuevos = []

        with ARCHIVO_EVENTOS.open("a", encoding="utf-8") as f:
            for evento in eventos:
                if not isinstance(evento, dict):
                    continue

                identificador = identificador_evento(evento)
                if identificador in ids_existentes:
                    continue

                registro = {
                    "id_evento": identificador,
                    "fecha_captura": datetime.now().astimezone().isoformat(
                        timespec="seconds"
                    ),
                    "evento": evento,
                }

                f.write(json.dumps(registro, ensure_ascii=False) + "\n")
                ids_existentes.add(identificador)
                nuevos.append(evento)

        mensaje = (
            f"Consulta correcta. Pendientes recibidos: {len(eventos)}. "
            f"Eventos nuevos archivados: {len(nuevos)}."
        )
        registrar_log(mensaje)

        print("SINCRONIZACIÓN DE GOOGLE SHEETS")
        print("--------------------------------")
        print(f"Eventos pendientes recibidos: {len(eventos)}")
        print(f"Eventos nuevos archivados: {len(nuevos)}")
        print(f"Archivo: {ARCHIVO_EVENTOS}")
        print(f"Registro: {ARCHIVO_LOG}")
        print("SQLite: sin modificaciones")
        print("Google Sheets: no se marcaron eventos como procesados")

        return 0

    except Exception as error:
        mensaje = f"ERROR: {type(error).__name__}: {str(error)}"
        registrar_log(mensaje)
        print(mensaje)
        return 1


if __name__ == "__main__":
    sys.exit(main())

