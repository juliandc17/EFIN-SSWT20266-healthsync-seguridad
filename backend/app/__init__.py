"""Fábrica de la aplicación Flask."""
import logging
import secrets

from flask import Flask, current_app, jsonify, request
from werkzeug.exceptions import HTTPException

from . import db, rutas_auth, rutas_generales, rutas_healthsync, rutas_internas
from .config import cargar_configuracion


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(cargar_configuracion())

    app.register_blueprint(rutas_generales.bp)
    app.register_blueprint(rutas_auth.bp)
    app.register_blueprint(rutas_internas.bp)
    app.register_blueprint(rutas_healthsync.bp)
    app.teardown_appcontext(db.cerrar)

    @app.after_request
    def cors(respuesta):
        # VULN-08 (remediado): antes se reflejaba cualquier Origin con
        # Allow-Credentials: true, lo que permitía a cualquier sitio hacer
        # solicitudes autenticadas contra la API. Ahora solo se añaden las
        # cabeceras CORS cuando el Origin está en la lista blanca
        # (ALLOWED_ORIGINS); cualquier otro origen no las recibe.
        origen = request.headers.get("Origin")
        if origen and origen.rstrip("/") in current_app.config["ALLOWED_ORIGINS"]:
            respuesta.headers["Access-Control-Allow-Origin"] = origen
            respuesta.headers["Access-Control-Allow-Credentials"] = "true"
            respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type"
            respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            respuesta.headers["Vary"] = "Origin"
        return respuesta

    @app.errorhandler(HTTPException)
    def error_http(error):
        return jsonify(error=error.description or error.name), error.code

    @app.errorhandler(Exception)
    def error_inesperado(error):
        # VULN-09 (remediado): ya no se devuelve el mensaje de la excepción,
        # el tipo ni el traceback en la respuesta JSON (podía filtrar rutas
        # internas, nombres de módulos o fragmentos de consultas). El detalle
        # completo sigue disponible para quien opera el servicio en el log,
        # junto con un identificador de incidente para correlacionarlo.
        id_incidente = secrets.token_hex(6)
        app.logger.exception("Error no controlado [incidente %s]", id_incidente)
        return jsonify(
            error="Ocurrió un error inesperado. Contacte a soporte con este identificador.",
            id_incidente=id_incidente,
        ), 500

    return app
