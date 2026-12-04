import json
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = (
    "https://script.google.com/macros/s/"
    "AKfycbzWhwH4uFzeTjmtDXsHOICWOLGiGZ5Np7JmPJXfIEGBn-sI4wCfwIcHlZida6MGM2I0/exec"
)
TOKEN_FILE = ROOT / "config" / "sheets_token.dpapi"
OUT = ROOT / "datos" / "recibidos"
OUT.mkdir(parents=True, exist_ok=True)

def obtener_token():
    comando = (
        "$ErrorActionPreference='Stop'; "
        "$c=(Get-Content -Raw -LiteralPath 'config\\sheets_token.dpapi').Trim(); "
        "$s=ConvertTo-SecureString $c; "
        "[Console]::Out.Write("
        "[System.Net.NetworkCredential]::new('', $s).Password)"
    )
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", comando],
        cwd=ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30
    )
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError("No se pudo obtener el token DPAPI.")
    return r.stdout.strip()

def main():
    token = obtener_token()
    url = URL + "?" + urlencode({"token": token, "modo": "filas"})
    req = Request(url, headers={"User-Agent": "Matriz-DGAAM-Fuente/1.0"})

    with urlopen(req, timeout=120) as response:
        datos = json.loads(response.read().decode("utf-8"))

    if not datos.get("ok") or not isinstance(datos.get("hojas"), dict):
        raise RuntimeError("Respuesta inválida de Google Sheets: " + str(datos))

    hojas = datos["hojas"]
    requeridas = ["2do 3O/S", "MABEL"]
    faltantes = [h for h in requeridas if h not in hojas]
    if faltantes:
        raise RuntimeError("Faltan pestañas en la respuesta: " + str(faltantes))

    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    archivo_json = OUT / f"fuente_google_sheets_{marca}.json"
    archivo_xlsx = OUT / "fuente_google_sheets_actual.xlsx"

    # Guardar la respuesta original íntegra, incluidos encabezados y filas.
    archivo_json.write_text(
        json.dumps(datos, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    resumen = {}
    with pd.ExcelWriter(archivo_xlsx, engine="openpyxl") as writer:
        for nombre in requeridas:
            contenido = hojas[nombre]
            if contenido.get("error"):
                raise RuntimeError(f"{nombre}: {contenido['error']}")

            encabezados = contenido.get("encabezados", [])
            filas = contenido.get("filas", [])

            if not encabezados:
                raise RuntimeError(f"La hoja {nombre} no tiene encabezados.")

            registros = []
            for fila in filas:
                valores = fila.get("valores", [])
                registro = {
                    encabezados[i]: valores[i] if i < len(valores) else ""
                    for i in range(len(encabezados))
                }
                registro["__FILA_ORIGEN__"] = fila.get("fila")
                registros.append(registro)

            df = pd.DataFrame(registros)
            nombre_excel = nombre.replace("/", "-").replace("\\", "-")[:31]
            df.to_excel(writer, sheet_name=nombre_excel, index=False)

            resumen[nombre] = {
                "filas": len(filas),
                "columnas": len(encabezados),
                "encabezados": encabezados
            }

    print("===== DESCARGA COMPLETADA =====")
    print("Fecha de consulta:", datos.get("fecha_consulta"))
    print("JSON original:", archivo_json)
    print("Excel actualizado:", archivo_xlsx)

    for nombre, info in resumen.items():
        print(f"\n--- {nombre} ---")
        print("Filas:", info["filas"])
        print("Columnas:", info["columnas"])
        print("Encabezados:", " | ".join(info["encabezados"]))

if __name__ == "__main__":
    main()
