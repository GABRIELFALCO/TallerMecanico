# Revisión y remediación de seguridad

Fecha de revisión: 3 de diciembre de 2026.

## Riesgo corregido

El endpoint de alta de cuenta de cliente permitía reclamar una ficha existente proporcionando el nombre, el correo y el RFC del taller. Esos datos identifican un registro, pero no prueban que quien se registra controle la cuenta de correo ni que esté autorizado por el cliente. Tras crear la cuenta, el usuario obtenía acceso de cliente a vehículos vinculados a ese correo.

El alta ahora requiere un código secreto de 256 bits generado por admin o recepción para una ficha activa del mismo taller. El servidor conserva solo SHA-256 del código; invalida códigos anteriores al emitir uno nuevo; consume el código con una actualización atómica; y lo limita a un uso y 48 horas. La activación exige además que nombre y correo coincidan con esa ficha. No se registra el secreto en logs.

El código se entrega a la persona fuera de banda, directamente por un canal confiable. No se envía correo automáticamente; el sistema no tiene configurado un servicio de correo.

## Datos sensibles en capturas

Las capturas de Caido compartidas en la conversación muestran encabezados Cookie con session_token. La configuración actual limita la sesión a 8 horas y esas capturas son de noviembre de 2026, por lo que esos tokens ya vencieron. Para futuras capturas o el video, oculta los encabezados Cookie y Authorization.

## Alertas de Caido

| Hallazgo reportado | Evaluación | Acción |
|---|---|---|
| Email Address Disclosed | La captura muestra que el login devuelve el correo de la misma cuenta que inició sesión. No evidencia exposición del correo de otra persona. | No se elimina el correo propio del contrato de sesión. Reabrir si una respuesta accesible sin autorización contiene datos ajenos. |
| Cookie without HttpOnly flag set | El cookie identificado es csrf_token, no session_token. La SPA necesita leer el token para enviarlo en X-CSRF-Token como double-submit. La cookie de sesión se configura HttpOnly. | Se conserva el diseño CSRF existente; cambiarlo requiere reemplazar el flujo double-submit completo. |
| User agent dependent response detected | Caido reportó una respuesta 500 para un User-Agent alternativo frente a una respuesta 200. El resultado aislado no identifica una falla ni su causa; no se confirmó que información sensible se filtre ni que el comportamiento sea controlado por la aplicación. | Pendiente de reproducir en una ejecución controlada y revisar logs del mismo instante. No se modifica el manejo de errores con base solo en esa señal. |

## Validación ejecutada

- Frontend: npm.cmd run build completó vue-tsc y Vite sin errores.
- Backend: .venv/Scripts/python.exe -m compileall -q server shared terminó correctamente.
- Revisión manual con SQLAlchemy y SQLite en memoria: creó tabla, invitación y hash; la activación válida creó la cuenta y la membresía customer; el segundo uso fue rechazado con HTTP 400.
- git diff --check no reportó errores después de quitar el espacio sobrante en PLAN.md.

## Pendiente de verificación

- Comprobar rechazo de código ausente, incorrecto, vencido, usado, revocado al generar uno nuevo y usado por segunda vez.
- Comprobar por HTTP que solo admin/recepción del taller emitan códigos y que no puedan emitirlos para otro taller.
- Completar una activación válida y confirmar acceso solo a vehículos del cliente correspondiente.
- Ejecutar el servidor en el entorno de desarrollo real: este entorno rechazó abrir el socket local (WinError 10013) y no tiene httpx2 para TestClient.
- Actualizar los registros existentes en DefectDojo con la evaluación y el estado de remediación. No se alteraron hallazgos externos automáticamente.
