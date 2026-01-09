from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3

app = Flask(__name__)
app.secret_key = "inventario_secret"

DB_NAME = "inventario.db"


# -----------------------
# BASE DE DATOS
# -----------------------
def conectar_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def ejecutar(query, params=()):
    with conectar_db() as db:
        db.execute(query, params)
        db.commit()


def consultar(query, params=()):
    with conectar_db() as db:
        return db.execute(query, params).fetchall()


# -----------------------
# INICIALIZAR TABLA
# -----------------------
ejecutar("""
CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    precio REAL CHECK(precio >= 0),
    stock INTEGER CHECK(stock >= 0)
)
""")


# -----------------------
# RUTAS
# -----------------------

@app.route("/")
def index():
    busqueda = request.args.get("q", "")

    if busqueda:
        productos = consultar(
            "SELECT * FROM productos WHERE nombre LIKE ?",
            (f"%{busqueda}%",)
        )
    else:
        productos = consultar("SELECT * FROM productos")

    total = sum(p["precio"] * p["stock"] for p in productos)

    return render_template(
        "index.html",
        productos=productos,
        total=total
    )


@app.route("/agregar", methods=["POST"])
def agregar():
    try:
        nombre = request.form["nombre"].strip()
        precio = float(request.form["precio"])
        stock = int(request.form["stock"])

        if not nombre:
            raise ValueError("Nombre vacío")

        ejecutar(
            "INSERT INTO productos (nombre, precio, stock) VALUES (?, ?, ?)",
            (nombre, precio, stock)
        )

        flash("Producto agregado correctamente", "success")

    except:
        flash("Error al agregar producto", "error")

    return redirect(url_for("index"))


@app.route("/vender/<int:id>", methods=["POST"])
def vender(id):
    ejecutar(
        "UPDATE productos SET stock = stock - 1 WHERE id = ? AND stock > 0",
        (id,)
    )
    return redirect(url_for("index"))


@app.route("/eliminar/<int:id>", methods=["POST"])
def eliminar(id):
    ejecutar("DELETE FROM productos WHERE id = ?", (id,))
    flash("Producto eliminado", "warning")
    return redirect(url_for("index"))


@app.route("/editar/<int:id>", methods=["GET", "POST"])
def editar(id):
    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        precio = float(request.form["precio"])
        stock = int(request.form["stock"])

        ejecutar(
            "UPDATE productos SET nombre = ?, precio = ?, stock = ? WHERE id = ?",
            (nombre, precio, stock, id)
        )

        flash("Producto actualizado correctamente", "success")
        return redirect(url_for("index"))

    producto = consultar(
        "SELECT * FROM productos WHERE id = ?",
        (id,)
    )

    if not producto:
        return "Producto no encontrado", 404

    return render_template("editar.html", producto=producto[0])


# -----------------------
# MAIN
# -----------------------
if __name__ == "__main__":
    app.run(debug=True)
