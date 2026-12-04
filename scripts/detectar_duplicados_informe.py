import sqlite3
import re
from pathlib import Path
from collections import defaultdict

db_path = Path("database/matriz_dgaam.db")
db = sqlite3.connect(db_path)
db.row_factory = sqlite3.Row

campos = [
    "numero", "tipo_documento", "numero_resolucion_directoral",
    "fecha_emision", "numero_informe", "fecha_informe",
    "expediente", "fecha_ingreso", "solicitud_numero",
    "administrado", "ruc", "instrumento_ambiental",
    "actividad", "codigo_actividad", "distrito",
    "provincia", "departamento", "decision_administrativa"
]

def normalizar_informe(valor):
    valor = str(valor or "").strip().upper()
    valor = re.sub(r"[-/ ]?20\d{2}$", "", valor)
    digitos = re.sub(r"\D", "", valor)
    return digitos.lstrip("0") or digitos

filas = db.execute(
    "SELECT id, " + ", ".join(f'"{c}"' for c in campos) +
    " FROM registros ORDER BY id"
).fetchall()

grupos = defaultdict(list)

for fila in filas:
    informe = normalizar_informe(fila["numero_informe"])
    if not informe:
        continue

    clave = tuple(
        fila[c] for c in campos
        if c not in ("numero", "numero_informe")
    ) + (informe,)

    grupos[clave].append(fila)

duplicados = [
    grupo for grupo in grupos.values()
    if len(grupo) > 1
]

print("GRUPOS DE POSIBLES DUPLICADOS:", len(duplicados))
print("FILAS INVOLUCRADAS:", sum(len(g) for g in duplicados))

for grupo in duplicados[:30]:
    print("-" * 70)
    for fila in grupo:
        print(
            "ID:", fila["id"],
            "| N.º:", fila["numero"],
            "| RD:", fila["numero_resolucion_directoral"],
            "| INFORME:", fila["numero_informe"],
            "| EXPEDIENTE:", fila["expediente"],
            "| SOLICITUD:", fila["solicitud_numero"]
        )

db.close()
