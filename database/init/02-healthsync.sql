-- Módulos HealthSync
-- Ejecutar después de 01-base.sql

-- Perfil extendido de cuentas
ALTER TABLE cuentas
  ADD COLUMN fecha_nacimiento DATE NULL,
  ADD COLUMN foto_documento  VARCHAR(255) NULL,
  ADD COLUMN codigo_referido VARCHAR(16)  NULL,
  ADD COLUMN referido_por    BIGINT UNSIGNED NULL,
  ADD COLUMN puntos_referido INT NOT NULL DEFAULT 0,
  ADD COLUMN creditos        DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  ADD COLUMN es_premium      TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN especialidad    VARCHAR(120) NULL COMMENT 'Solo profesionales';

-- Dispositivos wearable vinculados
CREATE TABLE IF NOT EXISTS wearables (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id_paciente BIGINT UNSIGNED NOT NULL,
    nombre      VARCHAR(120) NOT NULL,
    token       VARCHAR(64)  NOT NULL UNIQUE,
    vinculado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_paciente) REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Métricas importadas del wearable
CREATE TABLE IF NOT EXISTS metricas_wearable (
    id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id_wearable   BIGINT UNSIGNED NOT NULL,
    id_paciente   BIGINT UNSIGNED NOT NULL,
    tipo_metrica  ENUM('frecuencia_cardiaca','pasos','saturacion_oxigeno','sueno') NOT NULL,
    valor         DECIMAL(10,3) NOT NULL,
    unidad        VARCHAR(30) NOT NULL,
    registrado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_wearable)  REFERENCES wearables(id) ON DELETE CASCADE,
    FOREIGN KEY (id_paciente)  REFERENCES cuentas(id)  ON DELETE CASCADE,
    INDEX ix_metricas_paciente_tipo (id_paciente, tipo_metrica),
    INDEX ix_metricas_fecha (registrado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Consultas médicas virtuales
CREATE TABLE IF NOT EXISTS consultas (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id_paciente     BIGINT UNSIGNED NOT NULL,
    id_profesional  BIGINT UNSIGNED NOT NULL,
    fecha_hora      DATETIME NULL,
    motivo          VARCHAR(500) NULL,
    costo_creditos  DECIMAL(10,2) NOT NULL DEFAULT 2.00,
    estado          ENUM('solicitada','agendada','confirmada','en_curso','completada','rechazada','cancelada') NOT NULL DEFAULT 'solicitada',
    consentimiento_wearable TINYINT(1) NOT NULL DEFAULT 0,
    notas_clinicas  TEXT NULL,
    diagnostico     VARCHAR(500) NULL,
    creado_en       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_paciente)    REFERENCES cuentas(id) ON DELETE CASCADE,
    FOREIGN KEY (id_profesional) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_consultas_paciente (id_paciente),
    INDEX ix_consultas_profesional (id_profesional)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Alertas de salud configuradas por el paciente
CREATE TABLE IF NOT EXISTS alertas_salud (
    id                BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id_paciente       BIGINT UNSIGNED NOT NULL,
    id_profesional    BIGINT UNSIGNED NULL COMMENT 'Profesional a notificar (opcional)',
    tipo_metrica      ENUM('frecuencia_cardiaca','pasos','saturacion_oxigeno','sueno') NOT NULL,
    operador          ENUM('mayor_que','menor_que') NOT NULL,
    umbral            DECIMAL(10,3) NOT NULL,
    activa            TINYINT(1) NOT NULL DEFAULT 1,
    notificar_profesional TINYINT(1) NOT NULL DEFAULT 0,
    creado_en         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_paciente)    REFERENCES cuentas(id) ON DELETE CASCADE,
    FOREIGN KEY (id_profesional) REFERENCES cuentas(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Historial de notificaciones de alerta enviadas
CREATE TABLE IF NOT EXISTS notificaciones_alerta (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id_alerta   BIGINT UNSIGNED NOT NULL,
    id_paciente BIGINT UNSIGNED NOT NULL,
    valor_detectado DECIMAL(10,3) NOT NULL,
    enviado_en  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_alerta)   REFERENCES alertas_salud(id) ON DELETE CASCADE,
    FOREIGN KEY (id_paciente) REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Transferencias de crédito entre usuarios
CREATE TABLE IF NOT EXISTS transferencias (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id_origen   BIGINT UNSIGNED NOT NULL,
    id_destino  BIGINT UNSIGNED NOT NULL,
    monto       DECIMAL(10,2) NOT NULL,
    concepto    VARCHAR(250) NULL,
    creado_en   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_origen)  REFERENCES cuentas(id) ON DELETE CASCADE,
    FOREIGN KEY (id_destino) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_transferencias_origen  (id_origen),
    INDEX ix_transferencias_destino (id_destino)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Canjeos de puntos por suscripción premium
CREATE TABLE IF NOT EXISTS canjeos_puntos (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id_cuenta   BIGINT UNSIGNED NOT NULL,
    puntos_usados INT NOT NULL,
    meses_otorgados INT NOT NULL,
    creado_en   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_cuenta) REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;