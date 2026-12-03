# Segundo factor de autenticación por WhatsApp

## Flujo

1. La persona ingresa con su correo y contraseña actuales.
2. Si ya verificó su teléfono, la API envía un OTP de seis dígitos a WhatsApp.
3. El código vence en cinco minutos, se invalida al reenviarlo y solo se acepta una vez.
4. La API crea la sesión únicamente cuando verifica el OTP.
5. Las cuentas existentes sin teléfono verificado deben registrar un número y confirmar el código antes de entrar. Los clientes reciben el código al teléfono de su ficha; el administrador de taller agrega y verifica el de su cuenta durante el primer acceso.

## Límites y recuperación

- Contraseña: tres fallos por correo en una ventana de 15 minutos; el tercer fallo bloquea durante 15 minutos.
- OTP: tres códigos incorrectos por cuenta en una ventana de 15 minutos, aun si se solicitó un nuevo código; el bloqueo dura 15 minutos.
- Envíos: tres mensajes por teléfono cada 15 minutos. El contador se conserva incluso si Meta falla o vence la conexión.
- Un administrador autenticado puede retirar los bloqueos de una cuenta con `POST /api/auth/admin/unlock` y el correo de la persona. La sesión del administrador debe pertenecer a un taller activo.
- Para recuperar una cuenta cuyo teléfono ya no está disponible, ese administrador puede enviar `reset_whatsapp: true`; la persona deberá registrar y verificar un nuevo número en su siguiente acceso.
- Al aplicar la migración de MFA, se revocan una sola vez las sesiones anteriores que se habían creado sin segundo factor.
- Los identificadores de correo y teléfono usados por los límites se guardan como HMAC; nunca se guardan OTP en texto claro ni se registran en logs.

## Requisitos de Meta

Configura en el servidor, nunca en el frontend:

| Variable | Uso |
|---|---|
| `WHATSAPP_ACCESS_TOKEN` | Token de acceso de WhatsApp Cloud API. |
| `WHATSAPP_PHONE_NUMBER_ID` | ID del número emisor de WhatsApp Business. |
| `WHATSAPP_OTP_TEMPLATE` | Nombre de una plantilla de autenticación aprobada; el valor inicial es `login_otp`. |
| `WHATSAPP_TEMPLATE_LANGUAGE` | Código de idioma exacto de la plantilla; el valor inicial es `es_MX`. |
| `WHATSAPP_GRAPH_API_VERSION` | Versión de Graph API; se puede cambiar sin publicar código. |

La plantilla debe pertenecer a la categoría **AUTHENTICATION**, tener el parámetro de código en el cuerpo y un botón OTP tipo URL/COPY CODE compatible con la petición, con vencimiento de cinco minutos. La API no se considera lista para producción hasta que las credenciales estén configuradas y Meta apruebe la plantilla. No pegues los tokens en el chat ni en archivos versionados.

## Rutas

- `POST /api/auth/login`: valida correo y contraseña; solicita el OTP o indica que se debe registrar el teléfono.
- `POST /api/auth/whatsapp/enroll`: valida de nuevo las credenciales y envía el primer código al número indicado.
- `POST /api/auth/whatsapp/resend`: invalida el código anterior y emite otro respetando el límite de envíos.
- `POST /api/auth/whatsapp/verify`: valida el código de un solo uso y recién entonces crea la cookie de sesión.
- `POST /api/auth/admin/unlock`: permite recuperar administrativamente los bloqueos temporales.

Los endpoints que modifican estado requieren CSRF, igual que el resto de la API.
