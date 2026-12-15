"""Registro, inicio y cierre de sesión — HealthSync.

Correcciones de seguridad aplicadas sobre la plantilla:
  - MD5 reemplazado por werkzeug generate_password_hash / check_password_hash (bcrypt).
  - SQL injection en ingresar() corregido: consulta parametrizada con %s.
  - Código de referido generado con secrets.token_urlsafe.
"""

import os
import secrets
from pathlib import Path

from flask import Blueprint, abort, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from . import correo
from .db import confirmar, consultar, ejecutar
from .seguridad import login_requerido, usuario_actual

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Carpeta donde se guardan las fotos de tarjetas profesionales
UPLOAD_DIR = Path("/app/uploads/documentos")
EXTENSIONES_PERMITIDAS = {"png", "jpg", "jpeg", "gif", "webp"}


def _datos() -> dict:
    return request.get_json(silent=True) or request.form.to_dict()


def _guardar_foto(campo: str = "foto_documento") -> str | None:
    """Guarda el archivo subido y devuelve la ruta relativa, o None si no hay."""
    archivo = request.files.get(campo)
    if not archivo or not archivo.filename:
        return None
    extension = archivo.filename.rsplit(".", 1)[-1].lower() if "." in archivo.filename else ""
    if extension not in EXTENSIONES_PERMITIDAS:
        return None
    nombre_seguro = f"{secrets.token_hex(12)}.{extension}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    archivo.save(UPLOAD_DIR / nombre_seguro)
    return f"documentos/{nombre_seguro}"


# ---------------------------------------------------------------------------
# Registro
# ---------------------------------------------------------------------------

@bp.post("/registro")
def registro():
    datos = _datos()
    nombre = str(datos.get("nombre", "")).strip()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    rol = datos.get("rol", "")
    codigo_referido_usado = str(datos.get("codigo_referido", "")).strip()

    if not nombre or not email or "@" not in email:
        abort(400, description="Nombre y correo son obligatorios.")
    if len(password) < 8:
        abort(400, description="La contraseña debe tener al menos 8 caracteres.")

    roles = current_app.config["CASO"]["roles"]
    # VULN-02 (remediado): antes solo se validaba que el rol existiera en el
    # caso, sin comprobar la bandera "registro_publico". Un rol como "admin"
    # (registro_publico=false) se podía asignar igual desde el autorregistro.
    # Ahora se exige además que el rol permita autorregistro.
    if rol not in roles or not roles.get(rol, {}).get("registro_publico"):
        abort(400, description="Rol inválido o no disponible para autorregistro.")

    # Verificar si el correo ya existe
    if consultar("SELECT id FROM cuentas WHERE email = %s", (email,), uno=True):
        return jsonify(error="El correo ya está registrado."), 409

    # Estado según si el rol requiere aprobación
    estado = "pendiente" if roles.get(rol, {}).get("requiere_aprobacion") else "activo"

    # Hash seguro de la contraseña (bcrypt vía werkzeug)
    password_hash = generate_password_hash(password)

    # Fecha de nacimiento (opcional)
    fecha_nacimiento = datos.get("fecha_nacimiento") or None

    # Especialidad (solo profesionales)
    especialidad = str(datos.get("especialidad", "")).strip() or None

    # Foto de documento (solo profesionales — se guarda en disco)
    ruta_foto = _guardar_foto("foto_documento") if rol == "profesional" else None

    # Código de referido único para este nuevo usuario
    nuevo_codigo = secrets.token_urlsafe(10)[:12]

    # Verificar si usó un código de referido válido
    id_referidor = None
    if codigo_referido_usado:
        referidor = consultar(
            "SELECT id FROM cuentas WHERE codigo_referido = %s AND estado = 'activo'",
            (codigo_referido_usado,),
            uno=True,
        )
        if referidor:
            id_referidor = referidor["id"]

    id_cuenta = ejecutar(
        """INSERT INTO cuentas
           (nombre, email, password_hash, rol, estado, codigo_referido, referido_por,
            fecha_nacimiento, foto_documento, especialidad)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (nombre, email, password_hash, rol, estado, nuevo_codigo, id_referidor,
         fecha_nacimiento, ruta_foto, especialidad),
    )
    confirmar()

    # Acumular puntos al referidor si aplica
    if id_referidor and estado == "activo":
        ejecutar(
            "UPDATE cuentas SET puntos_referido = puntos_referido + 10 WHERE id = %s",
            (id_referidor,),
        )
        confirmar()

    # Créditos iniciales para pacientes
    if rol == "paciente":
        ejecutar("UPDATE cuentas SET creditos = 10.00 WHERE id = %s", (id_cuenta,))
        confirmar()

    texto = (
        "Su cuenta fue creada y está pendiente de aprobación."
        if estado == "pendiente"
        else "Su cuenta fue creada y ya puede iniciar sesión."
    )
    correo.enviar(email, "Bienvenido a HealthSync", f"Hola {nombre}. {texto}")
    return jsonify(mensaje=texto, codigo_referido=nuevo_codigo), 201


# ---------------------------------------------------------------------------
# Inicio de sesión
# ---------------------------------------------------------------------------

@bp.post("/ingresar")
def ingresar():
    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))

    # Consulta parametrizada — sin interpolación de cadenas (evita SQL injection)
    cuenta = consultar(
        "SELECT * FROM cuentas WHERE email = %s",
        (email,),
        uno=True,
    )

    if not cuenta or not check_password_hash(cuenta["password_hash"], password):
        return jsonify(error="Correo o contraseña incorrectos."), 401

    if cuenta["estado"] != "activo":
        return jsonify(error=f"La cuenta está en estado '{cuenta['estado']}'."), 403

    session.permanent = True
    session["id_cuenta"] = cuenta["id"]
    session["nombre"] = cuenta["nombre"]
    session["email"] = cuenta["email"]
    session["rol"] = cuenta["rol"]

    return jsonify(usuario={
        "id": cuenta["id"],
        "nombre": cuenta["nombre"],
        "email": cuenta["email"],
        "rol": cuenta["rol"],
        "creditos": float(cuenta.get("creditos", 0)),
        "puntos_referido": cuenta.get("puntos_referido", 0),
        "codigo_referido": cuenta.get("codigo_referido", ""),
    })


# ---------------------------------------------------------------------------
# Cerrar sesión / perfil
# ---------------------------------------------------------------------------

@bp.route("/salir", methods=["GET", "POST"])
def salir():
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    cuenta = usuario_actual()
    if not cuenta:
        abort(401)
    datos = consultar("SELECT * FROM cuentas WHERE id = %s", (cuenta["id"],), uno=True)
    if not datos:
        abort(401)
    return jsonify(usuario={
        "id": datos["id"],
        "nombre": datos["nombre"],
        "email": datos["email"],
        "rol": datos["rol"],
        "creditos": float(datos.get("creditos", 0)),
        "puntos_referido": datos.get("puntos_referido", 0),
        "codigo_referido": datos.get("codigo_referido", ""),
        "es_premium": bool(datos.get("es_premium", 0)),
        "especialidad": datos.get("especialidad", ""),
    })
