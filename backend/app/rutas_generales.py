"""Rutas de soporte y ejemplos: salud, configuración, directorio, perfil y API externa."""
from flask import Blueprint, abort, current_app, jsonify, request, session

from . import api_externa
from .db import confirmar, consultar, ejecutar
from .seguridad import login_requerido

bp = Blueprint("general", __name__, url_prefix="/api")


@bp.get("/salud")
def salud():
    consultar("SELECT 1 AS ok", uno=True)
    return jsonify(estado="ok")


@bp.get("/config")
def config_publica():
    caso = current_app.config["CASO"]
    return jsonify(
        caso=caso["clave"],
        nombre=caso["nombre"],
        roles=caso["roles"],
        api_externa=current_app.config["EXTERNAL_API_BASE_URL"],
    )


# ----------------------------------------------------------------- Directorio
@bp.get("/directorio")
def directorio():
    """Busca cuentas activas por nombre. Ejemplo para el directorio o catálogo del caso."""
    termino = request.args.get("q", "")
    # VULN-01 (remediado): el patrón LIKE se parametriza en vez de concatenarse
    # en la cadena SQL, para que comillas u operadores SQL en "q" no alteren la consulta.
    resultados = consultar(
        "SELECT id, nombre, rol FROM cuentas "
        "WHERE estado = 'activo' AND nombre LIKE %s ORDER BY nombre",
        (f"%{termino}%",),
    )
    return jsonify(resultados=resultados)


# --------------------------------------------------------------------- Perfil

# VULN-03 (remediado): lista blanca de columnas que un perfil puede exponer.
# Nunca se incluye password_hash ni otros campos sensibles.
_CAMPOS_PERFIL_PUBLICO = (
    "id", "nombre", "email", "rol", "estado", "especialidad",
    "fecha_nacimiento", "creditos", "puntos_referido", "es_premium",
    "codigo_referido", "creado_en",
)

# VULN-04 (remediado): lista blanca de columnas que SE PUEDEN editar por esta
# ruta de autoservicio. Nunca incluye rol, estado ni creditos.
_CAMPOS_EDITABLES_CUENTA = ("nombre", "especialidad", "fecha_nacimiento")


@bp.get("/cuentas/<int:id_cuenta>")
@login_requerido
def ver_cuenta(id_cuenta):
    # VULN-03 (remediado): solo el dueño de la cuenta o un administrador pueden
    # consultarla; antes bastaba con tener sesión abierta (IDOR).
    usuario = session
    if id_cuenta != usuario.get("id_cuenta") and usuario.get("rol") != "admin":
        abort(403, description="No tiene permiso para ver esta cuenta.")
    cuenta = consultar(
        f"SELECT {', '.join(_CAMPOS_PERFIL_PUBLICO)} FROM cuentas WHERE id = %s",
        (id_cuenta,),
        uno=True,
    )
    if not cuenta:
        abort(404)
    return jsonify(cuenta=cuenta)


@bp.put("/cuentas/<int:id_cuenta>")
@login_requerido
def actualizar_cuenta(id_cuenta):
    # VULN-04 (remediado): esta ruta de autoservicio solo permite editar la
    # propia cuenta (el id ya no se toma del cliente para decidir el UPDATE),
    # y solo los campos de la lista blanca; rol, estado y creditos quedan
    # fuera de alcance (deben cambiarse por rutas administrativas con su
    # propia autorización).
    if id_cuenta != session.get("id_cuenta") and session.get("rol") != "admin":
        abort(403, description="Solo puede editar su propia cuenta.")
    datos = request.get_json(silent=True) or {}
    campos, valores = [], []
    for campo in _CAMPOS_EDITABLES_CUENTA:
        if campo in datos:
            campos.append(f"{campo} = %s")
            valores.append(datos[campo])
    if not campos:
        abort(400, description="No hay datos editables para actualizar.")
    valores.append(id_cuenta)
    ejecutar(f"UPDATE cuentas SET {', '.join(campos)} WHERE id = %s", tuple(valores))
    confirmar()
    if id_cuenta == session.get("id_cuenta") and "nombre" in datos:
        session["nombre"] = datos["nombre"]
    cuenta = consultar(
        f"SELECT {', '.join(_CAMPOS_PERFIL_PUBLICO)} FROM cuentas WHERE id = %s",
        (id_cuenta,),
        uno=True,
    )
    return jsonify(cuenta=cuenta)


# ---------------------------------------------------------------- API externa
@bp.get("/ejemplo/api-externa")
@login_requerido
def ejemplo_api_externa():
    """Consulta la API externa del caso (ruta de demostración)."""
    # VULN-05 (remediado): se retira el parámetro "url" de destino libre, que
    # permitía un SSRF a cualquier host alcanzable desde el backend (incluidos
    # servicios internos) y reenviaba la llave Bearer a ese destino. La ruta
    # solo consulta el destino fijo configurado para el caso.
    caso = current_app.config["CASO"]["clave"]
    try:
        if caso == "healthsync":
            respuesta = api_externa.get(
                api_externa.url("dataPoints"),
                params={"schema": "heart-rate", "usuario": session["id_cuenta"], "dias": 1},
            )
            return jsonify(fuente="Open mHealth (simulada)", muestras=respuesta.json()[:5])
        respuesta = api_externa.post(
            api_externa.url("chat/completions"),
            {"model": "simulado/eco-1", "messages": [{"role": "user", "content": "Hola desde la plantilla"}]},
        )
        return jsonify(fuente="OpenRouter (simulada)", respuesta=respuesta.json()["choices"][0]["message"]["content"])
    except api_externa.ErrorApiExterna as error:
        return jsonify(error=f"La API externa no respondió: {error}"), 502
