from pathlib import Path

ruta = Path("app.py")
contenido = ruta.read_text(encoding="utf-8")

marcador = '\nif __name__ == "__main__":'

if '@app.route("/registros")' not in contenido:
    ruta_registros = '''
@app.route("/registros")
def pagina_registros():
    return render_template("registros.html")

'''
    if marcador not in contenido:
        raise SystemExit("No se encontró el punto de inserción en app.py")
    contenido = contenido.replace(marcador, "\n" + ruta_registros + marcador)
    ruta.write_text(contenido, encoding="utf-8")

print("Ruta /registros habilitada.")
