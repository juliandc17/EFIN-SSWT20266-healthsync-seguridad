"""Carga de configuración desde variables de entorno."""
import json
import os
from datetime import timedelta
from pathlib import Path

RAIZ_CASOS = Path(__file__).resolve().parents[2] / "casos"


def cargar_caso() -> dict:
    """Lee casos/<caso>/caso.json: roles, cuentas de prueba y API externa."""
    caso = os.environ.get("CASO", "healthsync").lower()
    with open(RAIZ_CASOS / caso / "caso.json", encoding="utf-8") as archivo:
        datos = json.load(archivo)
    datos["clave"] = caso
    return datos


def parametros_db() -> dict:
    return {
        "host": os.environ.get("DB_HOST", "db"),
        "port": int(os.environ.get("DB_PORT", "3306")),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("MYSQL_ROOT_PASSWORD", "root"),
        "database": os.environ.get("MYSQL_DATABASE", "app"),
        "connection_timeout": 5,
    }


def _secreto_obligatorio(nombre: str, minimo: int = 32) -> str:
    """Lee un secreto de entorno sin valor de respaldo (VULN-06 / VULN-07).

    Antes, SECRET_KEY y WORKER_TOKEN tenían un valor por defecto ('plantilla-secreta',
    'worker-token') que además estaba publicado en .env.example. Quien conociera
    ese valor podía forjar una cookie de sesión como administrador o llamar a las
    rutas internas del worker. Ahora la aplicación falla al iniciar si el secreto
    no está definido o es demasiado corto, en vez de usar un valor conocido.
    """
    valor = os.environ.get(nombre, "")
    if len(valor) < minimo:
        raise RuntimeError(
            f"La variable de entorno {nombre} es obligatoria y debe tener al menos "
            f"{minimo} caracteres aleatorios. Genere una con: "
            "python -c \"import secrets; print(secrets.token_hex(32))\""
        )
    return valor


def _origenes_permitidos() -> list[str]:
    """Lista blanca de orígenes para CORS (VULN-08).

    Antes se reflejaba cualquier Origin recibido junto con
    Access-Control-Allow-Credentials: true, lo que permitía a una página
    atacante hacer solicitudes autenticadas y leer la respuesta. ALLOWED_ORIGINS
    admite una lista separada por comas; por defecto solo el origen del propio
    frontend servido por nginx.
    """
    configurados = os.environ.get("ALLOWED_ORIGINS", "http://localhost:8080")
    return [o.strip().rstrip("/") for o in configurados.split(",") if o.strip()]


def cargar_configuracion() -> dict:
    caso = cargar_caso()
    url_externa = os.environ.get("EXTERNAL_API_BASE_URL", "").strip() or caso["api_externa"]["url_simulador"]
    return {
        "SECRET_KEY": _secreto_obligatorio("SECRET_KEY", 32),
        "SESSION_COOKIE_NAME": "sesion",
        # VULN-08 (remediado): HttpOnly vuelve a True para que JavaScript no
        # pueda leer la cookie de sesión (antes se desactivaba para que el
        # frontend "revisara" la cookie; para eso ya existe GET /api/perfil).
        # Se agregan SameSite=Lax y, cuando la app corre detrás de HTTPS
        # (COOKIE_SECURE=1), el atributo Secure.
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": os.environ.get("COOKIE_SECURE", "0") == "1",
        "PERMANENT_SESSION_LIFETIME": timedelta(days=30),
        "CASO": caso,
        "DB": parametros_db(),
        "WORKER_TOKEN": _secreto_obligatorio("WORKER_TOKEN", 24),
        "ALLOWED_ORIGINS": _origenes_permitidos(),
        "SMTP_HOST": os.environ.get("SMTP_HOST", "mailpit"),
        "SMTP_PORT": int(os.environ.get("SMTP_PORT", "1025")),
        "MAIL_FROM": os.environ.get("MAIL_FROM", f"no-responder@{caso['clave']}.test"),
        "EXTERNAL_API_BASE_URL": url_externa.rstrip("/"),
        "EXTERNAL_API_KEY": os.environ.get("EXTERNAL_API_KEY", ""),
    }
