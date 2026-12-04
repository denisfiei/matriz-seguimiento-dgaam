from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from io import BytesIO
from openpyxl import load_workbook
from app import app, CAMPOS, conectar

cliente = app.test_client()

def probar_exportacion(nombre, parametros):
    respuesta = cliente.get("/api/registros", query_string={
        **parametros,
        "formato": "excel"
    })

    print(f"\n=== {nombre} ===")
    print("HTTP:", respuesta.status_code)
    assert respuesta.status_code == 200, respuesta.get_data(as_text=True)

    libro = load_workbook(BytesIO(respuesta.data), read_only=True)
    hoja = libro["Matriz documental"]

    encabezados = [celda.value for celda in hoja[1]]
    filas = sum(1 for _ in hoja.iter_rows(min_row=2))

    print("Columnas:", len(encabezados))
    print("Filas exportadas:", filas)
    print("Primeros encabezados:", encabezados[:5])
    print("Último encabezado:", encabezados[-1])

    assert encabezados == CAMPOS, "Los encabezados no coinciden con la matriz"
    assert filas > 0, "El Excel no contiene registros"

    libro.close()
    return filas

with conectar() as db:
    total_bd = db.execute("SELECT COUNT(*) FROM registros").fetchone()[0]

filas_todas = probar_exportacion("EXPORTACIÓN COMPLETA", {})
print("Registros en BD:", total_bd)
assert filas_todas == total_bd, "La exportación completa no coincide con la BD"

catalogos = cliente.get("/api/catalogos").get_json()
departamento = catalogos["departamentos"][0]

filas_filtradas = probar_exportacion(
    "EXPORTACIÓN POR DEPARTAMENTO",
    {"departamento": departamento}
)

with conectar() as db:
    esperado = db.execute(
        "SELECT COUNT(*) FROM registros WHERE departamento = ?",
        [departamento]
    ).fetchone()[0]

print("Departamento:", departamento)
print("Esperados:", esperado)
assert filas_filtradas == esperado, "La exportación filtrada no coincide"

print("\nTODAS LAS PRUEBAS DE EXCEL APROBADAS.")

