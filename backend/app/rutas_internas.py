"""Endpoints internos para el robot C++ (worker).

Cada petición debe traer el encabezado X-Internal-Token con WORKER_TOKEN.

Rutas:
  GET  /api/internal/pendientes          — profesionales pendientes (para robot de aprobación)
  POST /api/internal/aprobar/<id>        — aprobar profesional automáticamente
  GET  /api/internal/alertas/pendientes  — alertas activas con última métrica (para robot de monitoreo)
  POST /api/internal/alertas/disparar    — registrar disparo de alerta y enviar correo
"""
from flask import Blueprint, Response, abort, current_app, jsonify, request

from . import correo
from .db import confirmar, consultar, ejecutar

bp = Blueprint("interno", __name__, url_prefix="/api/internal")


@bp.before_request
def verificar_token():
    if request.headers.get("X-Internal-Token") != current_app.config["WORKER_TOKEN"]:
        abort(401)


# ---------------------------------------------------------------------------
# Robot 1: aprobación de profesionales (cada minuto)
# ---------------------------------------------------------------------------

@bp.get("/pendientes")
def pendientes():
    """Profesionales pendientes de aprobación, una por línea: id|nombre|email."""
    cuentas = consultar(
        "SELECT id, nombre, email FROM cuentas "
        "WHERE rol = 'profesional' AND estado = 'pendiente' ORDER BY id",
    )
    lineas = [f"{c['id']}|{c['nombre']}|{c['email']}" for c in cuentas]
    return Response("\n".join(lineas) + ("\n" if lineas else ""), mimetype="text/plain")


@bp.post("/aprobar/<int:id_cuenta>")
def aprobar_profesional(id_cuenta):
    """Aprueba automáticamente un profesional pendiente (invocado por el robot C++)."""
    cuenta = consultar(
        "SELECT * FROM cuentas WHERE id = %s AND rol = 'profesional' AND estado = 'pendiente'",
        (id_cuenta,), uno=True,
    )
    if not cuenta:
        return jsonify(error="No encontrado o ya procesado."), 404

    ejecutar("UPDATE cuentas SET estado = 'activo' WHERE id = %s", (id_cuenta,))
    confirmar()

    correo.enviar(
        cuenta["email"],
        "Cuenta de profesional activada — HealthSync",
        f"Hola {cuenta['nombre']}, tu documentación fue verificada y tu cuenta está activa. ¡Bienvenido!",
    )
    return jsonify(mensaje=f"Profesional #{id_cuenta} aprobado.")


# ---------------------------------------------------------------------------
# Robot 2: monitoreo de alertas de salud (cada segundo)
# ---------------------------------------------------------------------------

@bp.get("/alertas/pendientes")
def alertas_pendientes():
    """Alertas activas con la métrica más reciente de cada paciente.

    Formato de respuesta JSON:
    [
      {
        "id_alerta": 1,
        "id_paciente": 5,
        "email_paciente": "...",
        "nombre_paciente": "...",
        "tipo_metrica": "frecuencia_cardiaca",
        "operador": "mayor_que",
        "umbral": 120.0,
        "valor_actual": 125.5,
        "id_profesional": 3,
        "email_profesional": "...",
        "notificar_profesional": 1
      },
      ...
    ]
    Solo incluye alertas cuya métrica más reciente supera/cae bajo el umbral.
    """
    filas = consultar(
        """
        SELECT
            a.id              AS id_alerta,
            a.id_paciente,
            pa.email          AS email_paciente,
            pa.nombre         AS nombre_paciente,
            a.tipo_metrica,
            a.operador,
            a.umbral,
            m.valor           AS valor_actual,
            a.id_profesional,
            pr.email          AS email_profesional,
            a.notificar_profesional
        FROM alertas_salud a
        JOIN cuentas pa ON pa.id = a.id_paciente
        LEFT JOIN cuentas pr ON pr.id = a.id_profesional
        JOIN (
            SELECT id_paciente, tipo_metrica, valor,
                   ROW_NUMBER() OVER (PARTITION BY id_paciente, tipo_metrica ORDER BY registrado_en DESC) AS rn
            FROM metricas_wearable
        ) m ON m.id_paciente = a.id_paciente AND m.tipo_metrica = a.tipo_metrica AND m.rn = 1
        WHERE a.activa = 1
          AND (
            (a.operador = 'mayor_que' AND m.valor > a.umbral) OR
            (a.operador = 'menor_que' AND m.valor < a.umbral)
          )
        """
    )
    return jsonify(alertas=filas)


@bp.post("/alertas/disparar")
def disparar_alerta():
    """Registra una notificación de alerta y envía correos.

    Body JSON: { "id_alerta": 1, "valor_detectado": 125.5 }
    """
    datos = request.get_json(silent=True) or {}
    id_alerta = datos.get("id_alerta")
    valor = datos.get("valor_detectado")
    if not id_alerta or valor is None:
        abort(400)

    alerta = consultar(
        """SELECT a.*, pa.email AS email_paciente, pa.nombre AS nombre_paciente,
                  pr.email AS email_profesional, pr.nombre AS nombre_profesional
           FROM alertas_salud a
           JOIN cuentas pa ON pa.id = a.id_paciente
           LEFT JOIN cuentas pr ON pr.id = a.id_profesional
           WHERE a.id = %s""",
        (id_alerta,), uno=True,
    )
    if not alerta:
        return jsonify(error="Alerta no encontrada."), 404

    # Registrar en historial
    ejecutar(
        "INSERT INTO notificaciones_alerta (id_alerta, id_paciente, valor_detectado) VALUES (%s, %s, %s)",
        (id_alerta, alerta["id_paciente"], valor),
    )
    confirmar()

    # Correo al paciente
    operador_txt = "superó" if alerta["operador"] == "mayor_que" else "cayó por debajo de"
    correo.enviar(
        alerta["email_paciente"],
        f"Alerta de salud: {alerta['tipo_metrica']} — HealthSync",
        f"Hola {alerta['nombre_paciente']}, tu métrica {alerta['tipo_metrica']} {operador_txt} "
        f"el umbral de {alerta['umbral']}. Valor detectado: {valor}.",
    )

    # Correo al profesional si aplica
    if alerta.get("notificar_profesional") and alerta.get("email_profesional"):
        correo.enviar(
            alerta["email_profesional"],
            f"Alerta de paciente: {alerta['nombre_paciente']} — HealthSync",
            f"El paciente {alerta['nombre_paciente']} tiene una alerta de {alerta['tipo_metrica']}. "
            f"Valor: {valor} (umbral: {alerta['umbral']}).",
        )

    return jsonify(mensaje="Alerta registrada y notificaciones enviadas.")
