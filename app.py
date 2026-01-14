import os
from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

DB_NAME = os.getenv("DB_NAME")


# base de datos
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


# Crear tablas
ejecutar("""
CREATE TABLE IF NOT EXISTS proveedores (     
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    contacto TEXT,
    telefono TEXT,
    email TEXT
)
""")   # Tabla de proveedores

ejecutar("""
CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    precio_compra REAL CHECK(precio_compra >= 0),
    precio_venta REAL CHECK(precio_venta >= 0),
    stock INTEGER CHECK(stock >= 0),
    proveedor_id INTEGER,
    FOREIGN KEY(proveedor_id) REFERENCES proveedores(id)
)
""")  # Tabla de productos

ejecutar("""
CREATE TABLE IF NOT EXISTS ventas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    producto_id INTEGER NOT NULL,
    cantidad INTEGER CHECK(cantidad > 0),
    precio_unitario REAL CHECK(precio_unitario >= 0),
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(producto_id) REFERENCES productos(id)
)
""")  # Tabla de ventas

ejecutar("""
CREATE TABLE IF NOT EXISTS movimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT CHECK(tipo IN ('ingreso','gasto')),
    descripcion TEXT,
    monto REAL CHECK(monto >= 0),
    fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")  # Tabla de movimientos financieros


# ruta de búsqueda / dashboard
@app.route("/")
def index():
    busqueda = request.args.get("q", "")

    if busqueda:
        productos = consultar("""
            SELECT p.*, pr.nombre AS proveedor
            FROM productos p
            LEFT JOIN proveedores pr ON p.proveedor_id = pr.id
            WHERE p.nombre LIKE ?
        """, (f"%{busqueda}%",))
    else:
        productos = consultar("""
            SELECT p.*, pr.nombre AS proveedor
            FROM productos p
            LEFT JOIN proveedores pr ON p.proveedor_id = pr.id
        """)

    proveedores = consultar("SELECT * FROM proveedores")

    # 🔧 calcular métricas
    total = sum(p["precio_compra"] * p["stock"] for p in productos)
    stock_bajo = sum(1 for p in productos if p["stock"] <= 5)
    ganancia_estimada = sum((p["precio_venta"] - p["precio_compra"]) * p["stock"] for p in productos)

    # total vendido
    resultado = consultar("SELECT SUM(cantidad * precio_unitario) AS total FROM ventas")
    total_vendido = resultado[0]["total"] or 0

    # balance financiero
    movimientos = consultar("SELECT * FROM movimientos")
    total_ingresos = sum(m["monto"] for m in movimientos if m["tipo"] == "ingreso")
    total_gastos = sum(m["monto"] for m in movimientos if m["tipo"] == "gasto")
    balance = total_ingresos - total_gastos

    return render_template(
        "index.html",
        productos=productos,
        proveedores=proveedores,
        total=total,
        stock_bajo=stock_bajo,
        ganancia_estimada=ganancia_estimada,
        total_vendido=total_vendido,
        balance=balance
    )

#ruta de agregar producsots
@app.route("/agregar", methods=["POST"])
def agregar():
    try:
        nombre = request.form["nombre"].strip()
        precio_compra = float(request.form["precio_compra"])
        precio_venta = float(request.form["precio_venta"])
        stock = int(request.form["stock"])
        proveedor_id = int(request.form["proveedor_id"])

        if not nombre:
            raise ValueError("Nombre vacío")

        ejecutar(
            "INSERT INTO productos (nombre, precio_compra, precio_venta, stock, proveedor_id) VALUES (?, ?, ?, ?, ?)",
            (nombre, precio_compra, precio_venta, stock, proveedor_id)
        )

        flash("Producto agregado correctamente", "success")

    except Exception as e:
        flash(f"Error al agregar producto: {e}", "error")

    return redirect(url_for("index"))


#ruta de vender productos
@app.route("/vender/<int:id>", methods=["POST"])
def vender(id):
    # Buscar producto
    producto = consultar("SELECT * FROM productos WHERE id = ?", (id,))
    if not producto or producto[0]["stock"] <= 0:
        flash("No hay stock disponible", "error")
        return redirect(url_for("index"))

    # Insertar venta
    ejecutar(
        "INSERT INTO ventas (producto_id, cantidad, precio_unitario) VALUES (?, ?, ?)",
        (id, 1, producto[0]["precio_venta"])
    )

    # Actualizar stock
    ejecutar(
        "UPDATE productos SET stock = stock - 1 WHERE id = ?",
        (id,)
    )

    flash("Venta registrada", "success")
    return redirect(url_for("index"))

#ruta de ver historial de ventas
@app.route("/ventas")
def ventas():
    registros = consultar("""
        SELECT v.id, p.nombre, v.cantidad, v.precio_unitario, v.fecha
        FROM ventas v
        JOIN productos p ON v.producto_id = p.id
        ORDER BY v.fecha DESC
    """)
    return render_template("ventas.html", ventas=registros)


#ruta de eliminar productos
@app.route("/eliminar/<int:id>", methods=["POST"])
def eliminar(id):
    ejecutar("DELETE FROM productos WHERE id = ?", (id,))
    flash("Producto eliminado", "warning")
    return redirect(url_for("index"))

#ruta de editar protudcots
@app.route("/editar/<int:id>", methods=["GET", "POST"])
def editar(id):
    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        precio_compra = float(request.form["precio_compra"])
        precio_venta = float(request.form["precio_venta"])
        stock = int(request.form["stock"])
        proveedor_id = int(request.form["proveedor_id"])

        ejecutar(
            "UPDATE productos SET nombre = ?, precio_compra = ?, precio_venta = ?, stock = ?, proveedor_id = ? WHERE id = ?",
            (nombre, precio_compra, precio_venta, stock, proveedor_id, id)
        )

        flash("Producto actualizado correctamente", "success")
        return redirect(url_for("index"))

    producto = consultar("SELECT * FROM productos WHERE id = ?", (id,))
    proveedores = consultar("SELECT * FROM proveedores")

    if not producto:
        return "Producto no encontrado", 404

    return render_template("editar.html", producto=producto[0], proveedores=proveedores)


#ruta de movimientos financieros
@app.route("/movimientos", methods=["GET", "POST"])
def movimientos():
    if request.method == "POST":
        tipo = request.form["tipo"]   # ingreso o gasto
        descripcion = request.form["descripcion"].strip()
        monto = float(request.form["monto"])

        ejecutar(
            "INSERT INTO movimientos (tipo, descripcion, monto) VALUES (?, ?, ?)",
            (tipo, descripcion, monto)
        )

        flash("Movimiento registrado correctamente", "success")
        return redirect(url_for("movimientos"))

    registros = consultar("SELECT * FROM movimientos ORDER BY fecha DESC")
    total_ingresos = sum(m["monto"] for m in registros if m["tipo"] == "ingreso")
    total_gastos = sum(m["monto"] for m in registros if m["tipo"] == "gasto")
    balance = total_ingresos - total_gastos

    return render_template(
        "movimientos.html",
        registros=registros,
        total_ingresos=total_ingresos,
        total_gastos=total_gastos,
        balance=balance
    )

# Ruta de proveedores
@app.route("/proveedores", methods=["GET", "POST"])
def proveedores():
    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        contacto = request.form.get("contacto", "").strip()
        telefono = request.form.get("telefono", "").strip()
        email = request.form.get("email", "").strip()

        if not nombre:
            flash("El nombre del proveedor es obligatorio", "error")
        else:
            ejecutar(
                "INSERT INTO proveedores (nombre, contacto, telefono, email) VALUES (?, ?, ?, ?)",
                (nombre, contacto, telefono, email)
            )
            flash("Proveedor agregado correctamente", "success")

        return redirect(url_for("proveedores"))

    registros = consultar("SELECT * FROM proveedores ORDER BY id DESC")
    return render_template("proveedores.html", proveedores=registros)




if __name__ == "__main__":
    app.run(debug=True)
