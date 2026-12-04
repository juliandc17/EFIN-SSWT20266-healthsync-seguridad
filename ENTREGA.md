# Entrega — HealthSync

## Datos del grupo

| Campo | Valor |
|---|---|
| Nombre del grupo | HealthSync_UNI |
| Integrante 1 | Julian David Caicedo Pineda — juliancapi@unisabana.edu.co |

## Caso elegido
**HealthSync** — Plataforma de salud con pacientes, profesionales, wearables,
consultas virtuales, alertas de salud y sistema de créditos/referidos.

## Estado de los módulos

| Módulo                                                 | Estado | Notas |
|--------------------------------------------------------|--------|-------|
| Registro e inicio de sesión                            | Completo |      |
| Panel de administración (aprobación de profesionales)  | Completo |      |
| Wearables (registro, importación de métricas)          | Completo |      |
| Consultas virtuales                                    | Completo |      |
| Alertas de salud                                       | Completo | Robot C++ dispara notificaciones |
| Transferencia de créditos                              | Completo |      |
| Sistema de referidos                                   | Completo |      |
| Robot de aprobación automática (C++)                   | Completo | Cada 60 s |
| Robot de monitoreo de alertas (C++)                    | Completo | Cada 1 s |

## Cuentas de prueba

| Rol | Email | Contraseña |
|---|---|---|
| Administrador | admin@healthsync.test | admin123 |
| Paciente 1 | paciente1@healthsync.test | prueba123 |
| Paciente 2 | paciente2@healthsync.test | prueba123 |
| Profesional 1 | profesional1@healthsync.test | prueba123 |
| Profesional 2 | profesional2@healthsync.test | prueba123 |

## Correos capturados
App disponible en: http://localhost:8080
Mailpit disponible en: http://localhost:8025
(Se capturan todos los correos de aprobación de profesionales y alertas de salud.)

![alt text](image.png)

## Flujos funcionales a verificar
1. **Registro de paciente con código de referido**: registrar un nuevo paciente
   usando el código de referido del paciente1 → el paciente1 gana 10 puntos.
   ![alt text](image-1.png)
2. **Aprobación manual de profesional**: ingresar como admin → Admin → Aprobar.
![alt text](image-2.png)
3. **Wearables**: ingresar como paciente1 → Wearables → Importar métricas.
![alt text](image-3.png)
4. **Alerta de salud**: la alerta de frecuencia cardíaca del paciente1 ya está
   configurada para dispararse con el valor de 135 bpm que está en la BD.
![alt text](image-4.png)
5. **Consulta con consentimiento**: paciente2 solicita consulta a profesional1
   → profesional1 la confirma → paciente2 otorga consentimiento de wearables.
![alt text](image-5.png)
6. **Transferencia de créditos**: transferir créditos entre dos cuentas de paciente.
![alt text](image-6.png)
