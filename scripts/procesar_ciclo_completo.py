import ctypes
import subprocess
import sys
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs"
LOG = LOG_DIR / "ciclo_completo.log"


ETAPAS = [
    ("1. Capturar eventos de Google Sheets", "scripts/sincronizar_google_sheets.py"),
    ("2. Descargar hojas completas", "scripts/descargar_fuente_google_sheets.py"),
    ("3. Conciliar y clasificar registros", "scripts/generar_reporte_cambios_sheets.py"),
    ("4. Insertar registros NUEVO validados", "scripts/cargar_cambios_google_sheets.py"),
    ("5. Completar campos vacíos verificables", "scripts/completar_registros_sheets.py"),
    ("6. Completar datos mineros y geografía mediante REINFO", "scripts/completar_datos_reinfo_sheets.py"),
    ("7. Confirmar eventos en Google Sheets", "scripts/confirmar_eventos_sheets.py"),
]


NOMBRE_MUTEX = "Local\\MatrizDGAAM_CicloCompleto"


def registrar(mensaje):
    fecha = datetime.now().astimezone().isoformat(timespec="seconds")
    linea = f"{fecha} | {mensaje}"
    print(linea, flush=True)

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as archivo:
        archivo.write(linea + "\n")


def adquirir_mutex():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [
        wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR
    ]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    handle = kernel32.CreateMutexW(
        None, False, NOMBRE_MUTEX
    )

    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    ERROR_ALREADY_EXISTS = 183

    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None

    return kernel32, handle


def ejecutar_etapa(nombre, ruta):
    script = ROOT / ruta

    if not script.is_file():
        raise RuntimeError(f"No existe el script: {script}")

    registrar(f"INICIO | {nombre}")

    resultado = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )

    if resultado.stdout.strip():
        for linea in resultado.stdout.rstrip().splitlines():
            registrar(f"  SALIDA | {linea}")

    if resultado.stderr.strip():
        for linea in resultado.stderr.rstrip().splitlines():
            registrar(f"  ERROR | {linea}")

    if resultado.returncode != 0:
        raise RuntimeError(
            f"{nombre} terminó con código {resultado.returncode}."
        )

    registrar(f"CORRECTO | {nombre}")


def main():
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    mutex = adquirir_mutex()

    if mutex is None:
        registrar("OMITIDO | Ya existe otro ciclo en ejecución.")
        return 0

    kernel32, handle = mutex

    try:
        registrar("=" * 55)
        registrar("INICIO DEL CICLO COMPLETO DGAAM")

        for nombre, ruta in ETAPAS:
            ejecutar_etapa(nombre, ruta)

        registrar("CICLO COMPLETO FINALIZADO CORRECTAMENTE.")
        return 0

    except subprocess.TimeoutExpired as error:
        registrar(f"ERROR | Tiempo agotado en una etapa: {error.cmd}")
        return 1

    except Exception as error:
        registrar(f"ERROR | {type(error).__name__}: {error}")
        registrar("CICLO INTERRUMPIDO. No se ejecutarán más etapas.")
        return 1

    finally:
        kernel32.CloseHandle(handle)
        registrar("FIN DE EJECUCIÓN")


if __name__ == "__main__":
    raise SystemExit(main())
