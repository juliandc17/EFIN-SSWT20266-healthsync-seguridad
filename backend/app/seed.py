"""Datos semilla HealthSync.

Se ejecuta una vez en cada arranque (servicio "seed").

Crea:
  • Cuenta de administrador (ADMIN_EMAIL / ADMIN_PASSWORD).
  • Cuentas de prueba de casos/healthsync/caso.json (password = SEED_PASSWORD).
  • Datos HealthSync: wearables, métricas de ejemplo, consulta de prueba y alerta.

Si una cuenta ya existe no la modifica. Las contraseñas se almacenan con bcrypt
(werkzeug.security.generate_password_hash) en lugar del MD5 original.
"""
import os
import sys
import time

import mysql.connector
from werkzeug.security import generate_password_hash

from .config import cargar_caso, parametros_db

# ---------------------------------------------------------------------------
# Conexión
# ---------------------------------------------------------------------------

def conectar(intentos: int = 30):
    for intento in range(1, intentos + 1):
        try:
            return mysql.connector.connect(**parametros_db(), autocommit=False)
        except mysql.connector.Error as error:
            print(f"[seed] Base de datos no disponible (intento {intento}): {error}", flush=True)
            time.sleep(2)
    raise SystemExit("[seed] No fue posible conectarse a la base de datos.")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _id_cuenta(cursor, email: str):
    cursor.execute("SELECT id FROM cuentas WHERE email = %s", (email.lower(),))
    row = cursor.fetchone()
    return row[0] if row else None


def crear_cuenta(cursor, nombre: str, email: str, password: str, rol: str,
                 estado: str = "activo", especialidad: str | None = None) -> int | None:
    """Crea una cuenta y devuelve su id. Si ya existe devuelve su id sin modificarla."""
    id_existente = _id_cuenta(cursor, email)
    if id_existente:
        return id_existente

    password_hash = generate_password_hash(password)
    extras = ""
    vals: list = [nombre, email.lower(), password_hash, rol, estado]
    if especialidad:
        extras = ", especialidad"
        vals.append(especialidad)

    cursor.execute(
        f"INSERT INTO cuentas (nombre, email, password_hash, rol, estado{extras}) "
        f"VALUES (%s, %s, %s, %s, %s{',%s' if especialidad else ''})",
        vals,
    )
    return cursor.lastrowid


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    caso = cargar_caso()
    seed_password = os.environ.get("SEED_PASSWORD", "prueba123")

    conn = conectar()
    cursor = conn.cursor()
    try:
        # ---- Cuentas base ----
        admin_id = crear_cuenta(
            cursor,
            "Administrador HealthSync",
            os.environ.get("ADMIN_EMAIL", "admin@healthsync.test"),
            os.environ.get("ADMIN_PASSWORD", "admin123"),
            "admin",
        )

        # Cuentas del caso
        ids: dict[str, int | None] = {}
        for cuenta in caso.get("cuentas_prueba", []):
            especialidad = "Medicina General" if cuenta["rol"] == "profesional" else None
            ids[cuenta["email"]] = crear_cuenta(
                cursor,
                cuenta["nombre"],
                cuenta["email"],
                seed_password,
                cuenta["rol"],
                estado="activo",
                especialidad=especialidad,
            )

        # Créditos iniciales para los pacientes (10 cada uno)
        for email, id_cuenta in ids.items():
            if id_cuenta and "paciente" in email:
                cursor.execute(
                    "UPDATE cuentas SET creditos = 10 WHERE id = %s AND creditos = 0",
                    (id_cuenta,),
                )

        # ---- Wearable de ejemplo para paciente1 ----
        p1_id = ids.get("paciente1@healthsync.test")
        if p1_id:
            cursor.execute(
                "SELECT id FROM wearables WHERE id_paciente = %s LIMIT 1", (p1_id,)
            )
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO wearables (id_paciente, nombre, token) "
                    "VALUES (%s, 'Mi pulsera SmartBand v2', 'tok-demo-p1')",
                    (p1_id,),
                )
                w_id = cursor.lastrowid

                # 24 métricas de frecuencia cardíaca simuladas
                metricas = []
                for h in range(24):
                    valor = 72 + (h % 7) - 3  # valores normales
                    metricas.append((p1_id, w_id, "frecuencia_cardiaca", float(valor), "bpm"))
                # Dos métricas fuera de rango para disparar alerta
                metricas.append((p1_id, w_id, "frecuencia_cardiaca", 135.0, "bpm"))
                metricas.append((p1_id, w_id, "saturacion_oxigeno", 85.0, "%"))

                cursor.executemany(
                    "INSERT INTO metricas_wearable (id_paciente, id_wearable, tipo_metrica, valor, unidad) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    metricas,
                )

        # ---- Consulta de ejemplo ----
        p2_id  = ids.get("paciente2@healthsync.test")
        pr1_id = ids.get("profesional1@healthsync.test")
        if p2_id and pr1_id:
            cursor.execute(
                "SELECT id FROM consultas WHERE id_paciente = %s AND id_profesional = %s LIMIT 1",
                (p2_id, pr1_id),
            )
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO consultas "
                    "(id_paciente, id_profesional, motivo, estado, consentimiento_wearable) "
                    "VALUES (%s, %s, 'Chequeo general de salud', 'solicitada', 0)",
                    (p2_id, pr1_id),
                )

        # ---- Alerta de salud de ejemplo para paciente1 ----
        if p1_id:
            cursor.execute(
                "SELECT id FROM alertas_salud WHERE id_paciente = %s LIMIT 1", (p1_id,)
            )
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO alertas_salud "
                    "(id_paciente, tipo_metrica, operador, umbral, activa, notificar_profesional) "
                    "VALUES (%s, 'frecuencia_cardiaca', 'mayor_que', 120.0, 1, 0)",
                    (p1_id,),
                )

        conn.commit()
        print(f"[seed] HealthSync: datos semilla insertados correctamente.", flush=True)
        return 0
    except Exception as exc:
        conn.rollback()
        print(f"[seed] ERROR: {exc}", flush=True)
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())