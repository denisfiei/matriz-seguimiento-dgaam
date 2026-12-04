import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
pend = pd.read_csv(p/"documentos_pendientes_vincular_vuf.csv", dtype=str).fillna("")

archivos = {
    "CONSOLIDADO 2026": "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv",
    "CARLA": "CONSOLIDADO_desde_22_04_de_2026_CARLA.csv",
    "VICTORIA": "CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv",
    "Hoja 1": "CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv",
}

for hoja, archivo in archivos.items():
    muestra = pend[pend["hoja_auditada"] == hoja].head(5)
    if muestra.empty:
        continue

    fuente = pd.read_csv(p/archivo, dtype=str, encoding="utf-8-sig").fillna("")
    print("\n" + "="*70)
    print("HOJA:", hoja)

    for _, r in muestra.iterrows():
        original = fuente[fuente["fila_origen"] == r["fila_origen"]]
        if not original.empty:
            fila = original.iloc[0]
            print("\nFILA EXCEL:", r["fila_origen"])
            for c, v in fila.items():
                if str(v).strip():
                    print(f"  {c}: {v}")
