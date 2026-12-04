from pathlib import Path
import pandas as pd

carpeta = Path("datos/procesados")

archivos = [
    "APROBADOS_FORMALIZADOS.csv",
    "FORMALIZADOS_FORMALIZADOS.csv",
    "DESAPROBADOS_Sheet1.csv",
    "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv",
    "CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv",
    "CONSOLIDADO_desde_22_04_de_2026_CARLA.csv",
    "CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv",
]

def buscar_columna(df, opciones):
    mapa = {str(c).replace("\ufeff", "").strip().upper(): c for c in df.columns}
    for opcion in opciones:
        if opcion.upper() in mapa:
            return mapa[opcion.upper()]
    return None

resultados = []

for nombre in archivos:
    df = pd.read_csv(carpeta / nombre, dtype=str, encoding="utf-8-sig").fillna("")

    col_exp = buscar_columna(df, [
        "EXPEDIENTE", "EXPEDIENTE (MPD)"
    ])
    col_vuf = buscar_columna(df, ["VUF"])
    col_sol = buscar_columna(df, [
        "Nº SOLICITUD", "Nº SOLICITUD / ESTADO"
    ])

    def conteo_distinto(col):
        if col is None:
            return None
        s = df[col].astype(str).str.strip()
        return s[~s.isin(["", "---", "--"])].nunique()

    def conteo_vacio(col):
        if col is None:
            return None
        return int(df[col].astype(str).str.strip().isin(["", "---", "--"]).sum())

    fila = {
        "archivo": nombre,
        "filas": len(df),
        "columna_expediente": col_exp or "",
        "expedientes_distintos": conteo_distinto(col_exp),
        "expedientes_vacios": conteo_vacio(col_exp),
        "vuf_distintos": conteo_distinto(col_vuf),
        "vuf_vacios": conteo_vacio(col_vuf),
        "solicitudes_distintas": conteo_distinto(col_sol),
    }
    resultados.append(fila)

    print(f"\n{nombre}")
    print(f"  Filas: {fila['filas']}")
    print(f"  Expedientes distintos: {fila['expedientes_distintos']}")
    print(f"  Expedientes vacíos: {fila['expedientes_vacios']}")
    print(f"  VUF distintos: {fila['vuf_distintos']}")
    print(f"  VUF vacíos: {fila['vuf_vacios']}")
    print(f"  Solicitudes distintas: {fila['solicitudes_distintas']}")

salida = carpeta / "inventario_calidad_fuentes.csv"
pd.DataFrame(resultados).to_csv(salida, index=False, encoding="utf-8-sig")
print(f"\nReporte actualizado: {salida}")
