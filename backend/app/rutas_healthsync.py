"""Rutas de negocio HealthSync — todos los módulos.

Módulos implementados:
  1. Gestión de profesionales (panel admin, aprobación)
  2. Wearables (vincular dispositivo, importar métricas)
  3. Consultas médicas virtuales (agendar, notas clínicas, historial)
  4. Alertas de salud (configurar umbrales, historial de notificaciones)
  5. Transferencias de crédito
  6. Directorio de profesionales
  7. Canjeo de puntos de referido
"""

from flask import Blueprint, abort, current_app, jsonify, request

from . import api_externa, correo
from .db import confirmar, consultar, ejecutar
from .seguridad import login_requerido, usuario_actual

bp = Blueprint("healthsync", __name__, url_prefix="/api/hs")


def _cuenta_actual():
    """Devuelve la fila completa de la cuenta activa."""
    u = usuario_actual()
    if not u:
        abort(401)
    return consultar("SELECT * FROM cuentas WHERE id = %s", (u["id"],), uno=True)


def _solo_rol(*roles):
    """Aborta con 403 si el usuario no tiene uno de los roles indicados."""
    u = usuario_actual()
    if not u or u.get("rol") not in roles:
        abort(403, description="Acceso denegado.")


# ===========================================================================
# 1. PANEL ADMIN — gestión de profesionales
# ===========================================================================

@bp.get("/admin/pendientes")
@login_requerido
def admin_pendientes():
    """Lista profesionales pendientes de aprobación."""
    _solo_rol("admin")
    filas = consultar(
        "SELECT id, nombre, email, foto_documento, creado_en FROM cuentas "
        "WHERE rol = 'profesional' AND estado = 'pendiente' ORDER BY creado_en",
    )
    return jsonify(pendientes=filas)


@bp.post("/admin/aprobar/<int:id_cuenta>")
@login_requerido
def admin_aprobar(id_cuenta):
    """Aprueba un profesional pendiente."""
    _solo_rol("admin")
    cuenta = consultar("SELECT * FROM cuentas WHERE id = %s AND rol = 'profesional'", (id_cuenta,), uno=True)
    if not cuenta:
        abort(404, description="Profesional no encontrado.")
    if cuenta["estado"] != "pendiente":
        return jsonify(error="La cuenta no está pendiente."), 409
    ejecutar("UPDATE cuentas SET estado = 'activo' WHERE id = %s", (id_cuenta,))
    confirmar()
    correo.enviar(
        cuenta["email"],
        "Cuenta aprobada — HealthSync",
        f"Hola {cuenta['nombre']}, tu cuenta de profesional ha sido aprobada. Ya puedes iniciar sesión.",
    )
    return jsonify(mensaje="Profesional aprobado.")


@bp.post("/admin/rechazar/<int:id_cuenta>")
@login_requerido
def admin_rechazar(id_cuenta):
    """Rechaza un profesional pendiente."""
    _solo_rol("admin")
    cuenta = consultar("SELECT * FROM cuentas WHERE id = %s AND rol = 'profesional'", (id_cuenta,), uno=True)
    if not cuenta:
        abort(404)
    ejecutar("UPDATE cuentas SET estado = 'rechazado' WHERE id = %s", (id_cuenta,))
    confirmar()
    correo.enviar(
        cuenta["email"],
        "Solicitud rechazada — HealthSync",
        f"Hola {cuenta['nombre']}, tu documentación no pudo ser verificada. Contáctanos para más información.",
    )
    return jsonify(mensaje="Solicitud rechazada.")


@bp.get("/admin/profesionales")
@login_requerido
def admin_profesionales():
    """Lista todos los profesionales (activos, pendientes, rechazados)."""
    _solo_rol("admin")
    filas = consultar(
        "SELECT id, nombre, email, estado, especialidad, creado_en FROM cuentas "
        "WHERE rol = 'profesional' ORDER BY creado_en DESC",
    )
    return jsonify(profesionales=filas)


# ===========================================================================
# 2. WEARABLES — vincular dispositivo e importar métricas
# ===========================================================================

@bp.get("/wearables")
@login_requerido
def listar_wearables():
    """Lista los wearables vinculados al paciente actual."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    filas = consultar("SELECT * FROM wearables WHERE id_paciente = %s", (cuenta["id"],))
    return jsonify(wearables=filas)


@bp.get("/wearables/paciente/<int:id_paciente>")
@login_requerido
def listar_wearables_paciente(id_paciente):
    """Profesional lista wearables de un paciente con consentimiento activo."""
    _solo_rol("profesional", "admin")
    cuenta = _cuenta_actual()
    if cuenta["rol"] == "profesional":
        consentimiento = consultar(
            "SELECT id FROM consultas WHERE id_paciente = %s AND id_profesional = %s "
            "AND consentimiento_wearable = 1 AND estado IN ('confirmada','en_curso','completada')",
            (id_paciente, cuenta["id"]),
            uno=True,
        )
        if not consentimiento:
            abort(403, description="El paciente no ha otorgado consentimiento.")
    filas = consultar("SELECT id, nombre, token FROM wearables WHERE id_paciente = %s", (id_paciente,))
    return jsonify(wearables=filas)


@bp.post("/wearables")
@login_requerido
def vincular_wearable():
    """Vincula un nuevo dispositivo wearable."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    datos = request.get_json(silent=True) or {}
    nombre = str(datos.get("nombre", "")).strip()
    if not nombre:
        abort(400, description="Nombre del dispositivo requerido.")

    import secrets
    token = secrets.token_hex(32)
    id_w = ejecutar(
        "INSERT INTO wearables (id_paciente, nombre, token) VALUES (%s, %s, %s)",
        (cuenta["id"], nombre, token),
    )
    confirmar()
    return jsonify(wearable={"id": id_w, "nombre": nombre, "token": token}), 201


@bp.delete("/wearables/<int:id_wearable>")
@login_requerido
def desvincular_wearable(id_wearable):
    """Desvincula un wearable del paciente."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    w = consultar("SELECT * FROM wearables WHERE id = %s AND id_paciente = %s", (id_wearable, cuenta["id"]), uno=True)
    if not w:
        abort(404)
    ejecutar("DELETE FROM wearables WHERE id = %s", (id_wearable,))
    confirmar()
    return jsonify(mensaje="Wearable desvinculado.")


@bp.post("/wearables/<int:id_wearable>/importar")
@login_requerido
def importar_metricas(id_wearable):
    """Importa métricas desde la API de Open mHealth (simulada)."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    w = consultar("SELECT * FROM wearables WHERE id = %s AND id_paciente = %s", (id_wearable, cuenta["id"]), uno=True)
    if not w:
        abort(404)

    # Consumir la API externa (simulada por mock-api) — Open mHealth /dataPoints
    base_url = current_app.config["EXTERNAL_API_BASE_URL"]
    # Mapeo esquema Open mHealth → tipo_metrica de la BD
    esquemas = {
        "frecuencia_cardiaca": "frecuencia_cardiaca",
        "pasos": "pasos",
        "saturacion_oxigeno": "saturacion_oxigeno",
        "horas_sueno": "sueno",
    }
    metricas_importadas = 0
    for esquema, tipo_metrica in esquemas.items():
        try:
            respuesta = api_externa.get(
                f"{base_url}/dataPoints",
                params={"schema": esquema, "usuario": str(cuenta["id"]), "dias": 1},
            )
            puntos = respuesta.json()
        except Exception:
            return jsonify(error="No se pudo conectar con la API de wearables."), 502

        for punto in puntos:
            cuerpo = punto.get("body", {})
            # El cuerpo tiene la forma {campo: {value, unit}}; buscamos el primer campo con value
            valor = None
            unidad = ""
            for campo_val in cuerpo.values():
                if isinstance(campo_val, dict) and "value" in campo_val:
                    valor = campo_val["value"]
                    unidad = campo_val.get("unit", "")
                    break
            if valor is not None:
                ejecutar(
                    "INSERT INTO metricas_wearable (id_wearable, id_paciente, tipo_metrica, valor, unidad) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (id_wearable, cuenta["id"], tipo_metrica, valor, unidad),
                )
                metricas_importadas += 1

    confirmar()
    return jsonify(importadas=metricas_importadas)


@bp.get("/wearables/<int:id_wearable>/metricas")
@login_requerido
def ver_metricas(id_wearable):
    """Devuelve las métricas almacenadas de un wearable."""
    cuenta = _cuenta_actual()
    # Paciente ve sus propias métricas; profesional puede ver las de un paciente con consentimiento
    if cuenta["rol"] == "paciente":
        w = consultar("SELECT id FROM wearables WHERE id = %s AND id_paciente = %s", (id_wearable, cuenta["id"]), uno=True)
        if not w:
            abort(404)
        id_paciente = cuenta["id"]
    elif cuenta["rol"] == "profesional":
        w = consultar("SELECT id_paciente FROM wearables WHERE id = %s", (id_wearable,), uno=True)
        if not w:
            abort(404)
        id_paciente = w["id_paciente"]
        # Verificar consentimiento: debe existir consulta con consentimiento_wearable = 1
        consentimiento = consultar(
            "SELECT id FROM consultas WHERE id_paciente = %s AND id_profesional = %s "
            "AND consentimiento_wearable = 1 AND estado IN ('confirmada','en_curso','completada')",
            (id_paciente, cuenta["id"]),
            uno=True,
        )
        if not consentimiento:
            abort(403, description="El paciente no ha otorgado consentimiento para ver sus métricas.")
    else:
        abort(403)

    tipo = request.args.get("tipo")
    limite = min(int(request.args.get("limite", 50)), 200)

    if tipo:
        filas = consultar(
            "SELECT tipo_metrica, valor, unidad, registrado_en FROM metricas_wearable "
            "WHERE id_paciente = %s AND tipo_metrica = %s ORDER BY registrado_en DESC LIMIT %s",
            (id_paciente, tipo, limite),
        )
    else:
        filas = consultar(
            "SELECT tipo_metrica, valor, unidad, registrado_en FROM metricas_wearable "
            "WHERE id_paciente = %s ORDER BY registrado_en DESC LIMIT %s",
            (id_paciente, limite),
        )

    return jsonify(metricas=filas)


# ===========================================================================
# 3. CONSULTAS MÉDICAS VIRTUALES
# ===========================================================================

@bp.get("/directorio")
def directorio_profesionales():
    """Directorio público de profesionales activos."""
    filas = consultar(
        "SELECT id, nombre, especialidad FROM cuentas "
        "WHERE rol = 'profesional' AND estado = 'activo' ORDER BY nombre",
    )
    return jsonify(profesionales=filas)


@bp.post("/consultas")
@login_requerido
def agendar_consulta():
    """Agenda una consulta y descuenta créditos al paciente."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    datos = request.get_json(silent=True) or {}
    id_profesional = datos.get("id_profesional")
    motivo = (datos.get("motivo") or "").strip()
    # fecha_hora es opcional: si no se envía se agenda para "pendiente por definir"
    fecha_hora = datos.get("fecha_hora") or None
    consentimiento = bool(datos.get("consentimiento_wearable", False))

    if not id_profesional:
        abort(400, description="Profesional es requerido.")

    profesional = consultar(
        "SELECT id, nombre FROM cuentas WHERE id = %s AND rol = 'profesional' AND estado = 'activo'",
        (id_profesional,),
        uno=True,
    )
    if not profesional:
        abort(404, description="Profesional no encontrado.")

    costo = 2.00  # créditos por consulta
    if float(cuenta.get("creditos", 0)) < costo:
        return jsonify(error="Saldo insuficiente de créditos."), 402

    # Descontar créditos
    ejecutar(
        "UPDATE cuentas SET creditos = creditos - %s WHERE id = %s AND creditos >= %s",
        (costo, cuenta["id"], costo),
    )

    id_consulta = ejecutar(
        "INSERT INTO consultas "
        "(id_paciente, id_profesional, fecha_hora, motivo, costo_creditos, consentimiento_wearable) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (cuenta["id"], id_profesional, fecha_hora, motivo or None, costo, 1 if consentimiento else 0),
    )
    confirmar()

    correo.enviar(
        cuenta["email"],
        "Consulta agendada — HealthSync",
        f"Hola {cuenta['nombre']}, tu consulta con el/la profesional {profesional['nombre']} fue registrada. "
        f"Motivo: {motivo or 'no especificado'}. Costo: {costo} créditos.",
    )
    return jsonify(consulta={"id": id_consulta, "costo": costo}), 201


@bp.get("/consultas")
@login_requerido
def historial_consultas():
    """Historial de consultas del usuario actual."""
    cuenta = _cuenta_actual()
    if cuenta["rol"] == "paciente":
        filas = consultar(
            """SELECT c.id, c.fecha_hora, c.estado, c.costo_creditos, c.diagnostico,
                      c.motivo, c.consentimiento_wearable,
                      p.nombre AS profesional, p.especialidad
               FROM consultas c
               JOIN cuentas p ON p.id = c.id_profesional
               WHERE c.id_paciente = %s ORDER BY c.fecha_hora DESC""",
            (cuenta["id"],),
        )
    elif cuenta["rol"] == "profesional":
        filas = consultar(
            """SELECT c.id, c.id_paciente, c.fecha_hora, c.estado, c.costo_creditos, c.diagnostico,
                      c.motivo, c.notas_clinicas, c.consentimiento_wearable,
                      p.nombre AS paciente
               FROM consultas c
               JOIN cuentas p ON p.id = c.id_paciente
               WHERE c.id_profesional = %s ORDER BY c.fecha_hora DESC""",
            (cuenta["id"],),
        )
    else:
        # Admin ve todas
        filas = consultar(
            """SELECT c.id, c.fecha_hora, c.estado, c.costo_creditos,
                      pa.nombre AS paciente, pr.nombre AS profesional
               FROM consultas c
               JOIN cuentas pa ON pa.id = c.id_paciente
               JOIN cuentas pr ON pr.id = c.id_profesional
               ORDER BY c.fecha_hora DESC LIMIT 100""",
        )
    return jsonify(consultas=filas)


@bp.patch("/consultas/<int:id_consulta>")
@login_requerido
def actualizar_consulta(id_consulta):
    """El profesional actualiza estado, notas clínicas y diagnóstico."""
    _solo_rol("profesional", "admin")
    cuenta = _cuenta_actual()
    consulta = consultar("SELECT * FROM consultas WHERE id = %s", (id_consulta,), uno=True)
    if not consulta:
        abort(404)
    if cuenta["rol"] == "profesional" and consulta["id_profesional"] != cuenta["id"]:
        abort(403)

    datos = request.get_json(silent=True) or {}
    campos = []
    vals = []
    for campo in ("estado", "notas_clinicas", "diagnostico"):
        if campo in datos:
            campos.append(f"{campo} = %s")
            vals.append(datos[campo])
    if not campos:
        abort(400, description="Nada que actualizar.")

    vals.append(id_consulta)
    ejecutar(f"UPDATE consultas SET {', '.join(campos)} WHERE id = %s", tuple(vals))
    confirmar()
    return jsonify(mensaje="Consulta actualizada.")


@bp.patch("/consultas/<int:id_consulta>/consentimiento")
@login_requerido
def actualizar_consentimiento(id_consulta):
    """El paciente actualiza su consentimiento de wearables en una consulta."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    consulta = consultar("SELECT * FROM consultas WHERE id = %s", (id_consulta,), uno=True)
    if not consulta:
        abort(404)
    if consulta["id_paciente"] != cuenta["id"]:
        abort(403)
    datos = request.get_json(silent=True) or {}
    valor = 1 if datos.get("consentimiento_wearable") else 0
    ejecutar(
        "UPDATE consultas SET consentimiento_wearable = %s WHERE id = %s",
        (valor, id_consulta),
    )
    confirmar()
    consulta_actualizada = consultar("SELECT * FROM consultas WHERE id = %s", (id_consulta,), uno=True)
    return jsonify(consulta=consulta_actualizada)


# ===========================================================================
# 4. ALERTAS DE SALUD
# ===========================================================================

@bp.get("/alertas")
@login_requerido
def listar_alertas():
    """Lista las alertas configuradas por el paciente."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    filas = consultar(
        """SELECT a.*, p.nombre AS nombre_profesional
           FROM alertas_salud a
           LEFT JOIN cuentas p ON p.id = a.id_profesional
           WHERE a.id_paciente = %s ORDER BY a.creado_en DESC""",
        (cuenta["id"],),
    )
    return jsonify(alertas=filas)


@bp.post("/alertas")
@login_requerido
def crear_alerta():
    """Crea una nueva alerta de salud."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    datos = request.get_json(silent=True) or {}
    tipo = datos.get("tipo_metrica")
    operador = datos.get("operador")
    umbral = datos.get("umbral")
    id_profesional = datos.get("id_profesional")
    notificar_prof = bool(datos.get("notificar_profesional", False))

    tipos_validos = {"frecuencia_cardiaca", "pasos", "saturacion_oxigeno", "sueno"}
    operadores_validos = {"mayor_que", "menor_que"}
    if tipo not in tipos_validos:
        abort(400, description="Tipo de métrica inválido.")
    if operador not in operadores_validos:
        abort(400, description="Operador inválido.")
    if umbral is None:
        abort(400, description="Umbral requerido.")

    # Validar profesional si se especifica
    if id_profesional:
        prof = consultar(
            "SELECT id FROM cuentas WHERE id = %s AND rol = 'profesional' AND estado = 'activo'",
            (id_profesional,), uno=True,
        )
        if not prof:
            abort(404, description="Profesional no encontrado.")

    id_alerta = ejecutar(
        "INSERT INTO alertas_salud (id_paciente, id_profesional, tipo_metrica, operador, umbral, notificar_profesional) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (cuenta["id"], id_profesional, tipo, operador, umbral, 1 if notificar_prof else 0),
    )
    confirmar()
    return jsonify(alerta={"id": id_alerta}), 201


@bp.patch("/alertas/<int:id_alerta>")
@login_requerido
def actualizar_alerta(id_alerta):
    """Activa o desactiva una alerta."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    alerta = consultar("SELECT * FROM alertas_salud WHERE id = %s AND id_paciente = %s", (id_alerta, cuenta["id"]), uno=True)
    if not alerta:
        abort(404)
    datos = request.get_json(silent=True) or {}
    activa = datos.get("activa")
    if activa is None:
        abort(400)
    ejecutar("UPDATE alertas_salud SET activa = %s WHERE id = %s", (1 if activa else 0, id_alerta))
    confirmar()
    return jsonify(mensaje="Alerta actualizada.")


@bp.delete("/alertas/<int:id_alerta>")
@login_requerido
def eliminar_alerta(id_alerta):
    """Elimina una alerta."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    alerta = consultar("SELECT id FROM alertas_salud WHERE id = %s AND id_paciente = %s", (id_alerta, cuenta["id"]), uno=True)
    if not alerta:
        abort(404)
    ejecutar("DELETE FROM alertas_salud WHERE id = %s", (id_alerta,))
    confirmar()
    return jsonify(mensaje="Alerta eliminada.")


@bp.get("/alertas/historial")
@login_requerido
def historial_alertas():
    """Historial de notificaciones de alerta enviadas al paciente."""
    _solo_rol("paciente")
    cuenta = _cuenta_actual()
    filas = consultar(
        """SELECT n.id, n.valor_detectado, n.enviado_en,
                  a.tipo_metrica, a.operador, a.umbral
           FROM notificaciones_alerta n
           JOIN alertas_salud a ON a.id = n.id_alerta
           WHERE n.id_paciente = %s ORDER BY n.enviado_en DESC LIMIT 100""",
        (cuenta["id"],),
    )
    return jsonify(historial=filas)


# ===========================================================================
# 5. TRANSFERENCIAS DE CRÉDITO
# ===========================================================================

@bp.post("/transferencias")
@login_requerido
def transferir():
    """Transfiere créditos a otro usuario."""
    cuenta = _cuenta_actual()
    datos = request.get_json(silent=True) or {}
    email_destino = str(datos.get("email_destino", "")).strip().lower()
    monto = float(datos.get("monto", 0))
    concepto = str(datos.get("concepto", "")).strip()[:250]

    if not email_destino:
        abort(400, description="Email de destino requerido.")
    if monto <= 0:
        abort(400, description="El monto debe ser mayor a cero.")
    if email_destino == cuenta["email"]:
        return jsonify(error="No puedes transferirte créditos a ti mismo."), 400

    destino = consultar(
        "SELECT id, nombre, email FROM cuentas WHERE email = %s AND estado = 'activo'",
        (email_destino,), uno=True,
    )
    if not destino:
        return jsonify(error="Usuario destino no encontrado o inactivo."), 404

    if float(cuenta.get("creditos", 0)) < monto:
        return jsonify(error="Saldo insuficiente."), 402

    # Transferencia atómica
    ejecutar("UPDATE cuentas SET creditos = creditos - %s WHERE id = %s AND creditos >= %s",
             (monto, cuenta["id"], monto))
    ejecutar("UPDATE cuentas SET creditos = creditos + %s WHERE id = %s",
             (monto, destino["id"]))
    ejecutar(
        "INSERT INTO transferencias (id_origen, id_destino, monto, concepto) VALUES (%s, %s, %s, %s)",
        (cuenta["id"], destino["id"], monto, concepto),
    )
    confirmar()

    correo.enviar(
        destino["email"],
        "Créditos recibidos — HealthSync",
        f"Hola {destino['nombre']}, recibiste {monto} créditos de {cuenta['nombre']}. Concepto: {concepto or 'Sin concepto'}.",
    )
    return jsonify(mensaje=f"Transferencia de {monto} créditos realizada.")


@bp.get("/transferencias")
@login_requerido
def historial_transferencias():
    """Historial de transferencias enviadas y recibidas."""
    cuenta = _cuenta_actual()
    enviadas = consultar(
        """SELECT t.id, t.monto, t.concepto, t.creado_en, d.nombre AS destino
           FROM transferencias t JOIN cuentas d ON d.id = t.id_destino
           WHERE t.id_origen = %s ORDER BY t.creado_en DESC""",
        (cuenta["id"],),
    )
    recibidas = consultar(
        """SELECT t.id, t.monto, t.concepto, t.creado_en, o.nombre AS origen
           FROM transferencias t JOIN cuentas o ON o.id = t.id_origen
           WHERE t.id_destino = %s ORDER BY t.creado_en DESC""",
        (cuenta["id"],),
    )
    saldo = consultar("SELECT creditos FROM cuentas WHERE id = %s", (cuenta["id"],), uno=True)
    return jsonify(enviadas=enviadas, recibidas=recibidas, saldo=float(saldo["creditos"]) if saldo else 0)


# ===========================================================================
# 6. PUNTOS DE REFERIDO — canjeo por suscripción premium
# ===========================================================================

@bp.post("/referidos/canjear")
@login_requerido
def canjear_puntos():
    """Canjea puntos de referido por meses de suscripción premium (10 pts = 1 mes)."""
    cuenta = _cuenta_actual()
    datos = request.get_json(silent=True) or {}
    # VULN-10 (remediado): "meses" no se validaba como positivo. Con un valor
    # negativo, costo_puntos quedaba negativo, la comprobación de saldo
    # insuficiente pasaba siempre y el UPDATE terminaba SUMANDO puntos y
    # activando premium gratis. Ahora se exige un entero >= 1.
    try:
        meses = int(datos.get("meses", 1))
    except (TypeError, ValueError):
        abort(400, description="meses debe ser un número entero.")
    if meses < 1:
        abort(400, description="meses debe ser un entero mayor o igual a 1.")
    costo_puntos = meses * 10

    if cuenta.get("puntos_referido", 0) < costo_puntos:
        return jsonify(error=f"Necesitas {costo_puntos} puntos. Tienes {cuenta.get('puntos_referido', 0)}."), 402

    ejecutar(
        "UPDATE cuentas SET puntos_referido = puntos_referido - %s, es_premium = 1 WHERE id = %s",
        (costo_puntos, cuenta["id"]),
    )
    ejecutar(
        "INSERT INTO canjeos_puntos (id_cuenta, puntos_usados, meses_otorgados) VALUES (%s, %s, %s)",
        (cuenta["id"], costo_puntos, meses),
    )
    confirmar()
    cuenta_actualizada = consultar(
        "SELECT creditos, puntos_referido FROM cuentas WHERE id = %s", (cuenta["id"],), uno=True
    )
    return jsonify(
        mensaje=f"{meses} mes(es) premium activado(s).",
        puntos_canjeados=costo_puntos,
        creditos_ganados=0,          # los puntos dan premium, no créditos directos
        puntos_restantes=cuenta_actualizada.get("puntos_referido", 0),
        creditos_ahora=cuenta_actualizada.get("creditos", 0),
    )


# ===========================================================================
# 7. PERFIL — actualizar datos propios
# ===========================================================================

@bp.patch("/perfil")
@login_requerido
def actualizar_perfil():
    """Actualiza nombre, especialidad y fecha de nacimiento del usuario."""
    cuenta = _cuenta_actual()
    datos = request.get_json(silent=True) or {}
    campos = []
    vals = []
    for campo in ("nombre", "especialidad", "fecha_nacimiento"):
        if campo in datos:
            campos.append(f"{campo} = %s")
            vals.append(datos[campo])
    if not campos:
        abort(400, description="Nada que actualizar.")
    vals.append(cuenta["id"])
    ejecutar(f"UPDATE cuentas SET {', '.join(campos)} WHERE id = %s", tuple(vals))
    confirmar()
    return jsonify(mensaje="Perfil actualizado.")
