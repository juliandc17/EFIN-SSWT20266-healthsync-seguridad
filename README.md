# HealthSync — Guía de instalación y ejecución

## Requisitos previos
- Docker Desktop 4.x o superior (incluye Docker Compose v2)
- Git
- Puerto 5173 (frontend), 8000 (backend), 9000 (mock-api), 8025 (Mailpit) disponibles

## Levantar todo en un comando

```bash
docker compose up --build
```

La primera vez tarda ~3 min mientras construye las imágenes. Las siguientes veces es mucho más rápido.

## URLs disponibles

| Servicio | URL |
|---|---|
| **Frontend** (app web) | http://localhost:8080 |
| **Backend** (API REST) | http://localhost:8000 (interno) |
| **Mailpit** (correos capturados) | http://localhost:8025 |
| **Mock-API** (wearables simulados) | http://localhost:9000 |

## Cuentas de prueba

| Rol | Email | Contraseña |
|---|---|---|
| Administrador | admin@healthsync.test | admin123 |
| Paciente 1 | paciente1@healthsync.test | prueba123 |
| Paciente 2 | paciente2@healthsync.test | prueba123 |
| Profesional 1 | profesional1@healthsync.test | prueba123 |
| Profesional 2 | profesional2@healthsync.test | prueba123 |

## Verificar el sistema

```bash
# Estado de los servicios
docker compose ps

# Logs del backend
docker compose logs backend -f

# Logs del robot C++
docker compose logs worker -f

# Logs del correo
docker compose logs mailpit
```

## Detener

```bash
docker compose down          # mantiene los datos
docker compose down -v       # borra también la base de datos
```

## Estructura del proyecto

```
healthsync/
├── backend/            # API Flask (Python)
│   └── app/
│       ├── rutas_auth.py          # Registro e inicio de sesión (bcrypt)
│       ├── rutas_healthsync.py    # Módulos de negocio HealthSync
│       ├── rutas_internas.py      # Endpoints para el robot C++
│       └── seed.py                # Datos de prueba iniciales
├── frontend/           # Vue 3 + Bootstrap 5
│   └── src/views/
│       ├── WearablesView.vue
│       ├── ConsultasView.vue
│       ├── AlertasView.vue
│       ├── TransferenciasView.vue
│       └── AdminView.vue
├── worker/             # Robot periódico C++ (libcurl)
│   └── src/robot.cpp  # Robot 1: aprobar profesionales | Robot 2: alertas
├── mock-api/           # Simulador API Open mHealth
├── database/init/      # Scripts SQL de inicialización
│   ├── 01-plantilla.sql
│   └── 02-healthsync.sql
└── docker-compose.yml
```

## Controles de seguridad implementados

| Vulnerabilidad original | Control aplicado |
|---|---|
| Contraseñas en MD5 | `werkzeug.security.generate_password_hash` (bcrypt) |
| SQL Injection en login | Consultas parametrizadas con `%s` |
| Tokens predecibles | `secrets.token_urlsafe(10)` para códigos de referido |
| Datos wearable sin consentimiento | Verificación de `consentimiento_wearable` en BD |
| Créditos negativos | Verificación de saldo antes de débito |

## Solución de problemas comunes

**El frontend no conecta con el backend:**
```bash
docker compose restart backend
```

**La base de datos no inicializa:**
```bash
docker compose down -v && docker compose up --build
```

**El worker C++ falla al compilar:**
```bash
docker compose logs worker
# Verifica que libcurl-dev esté instalado en el Dockerfile del worker
```
