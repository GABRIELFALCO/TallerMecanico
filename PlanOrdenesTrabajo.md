# Órdenes de trabajo — alcance y decisiones

> Actualizado: 3 de diciembre de 2026
> Estado: implementación en curso

## Alcance acordado

- La recepcionista registra el ingreso y puede corregir los datos de recepción mientras la orden esté activa.
- El admin consulta y puede cancelar cualquier orden del taller.
- El mecánico es un rol independiente de técnico. El admin puede crear una cuenta de mecánico y asignar el rol; también puede asignar cuentas existentes.
- El mecánico solo consulta las órdenes asignadas y agrega el diagnóstico y las refacciones. Guardar el diagnóstico completa la orden.
- Cada orden contiene un folio incremental único por taller, cliente, vehículo, entrada, salida estimada, kilometraje, nivel de combustible, síntomas y hasta diez fotos.
- Los datos del cliente y vehículo se guardan como instantánea dentro de la orden para conservar el historial aunque cambien sus fichas.
- No se admite más de una orden vigente para el mismo cliente, vehículo y día. Cancelar libera ese ingreso y permite registrar otro.
- Refacciones registradas por el mecánico: descripción, cantidad, costo unitario, subtotal e IVA fijo de 16%.
- La orden se imprime desde el navegador, incluye espacios para nombre y firma del cliente y del responsable del taller, y permite subir el escaneo firmado como PDF o imagen.
- Solo admin, recepción y mecánicos asignados pueden consultar órdenes. El rol técnico no tiene acceso al módulo.
- La vista del mecánico ocupa todo el ancho disponible; la tabla adapta sus datos a tarjetas en pantallas estrechas y “Consultar” abre el detalle en un panel superpuesto.
- La hoja imprimible debe mantener las dos líneas de firma y sus nombres en la misma página, sin generar una segunda página vacía.

## Estados

| Estado | Evento |
|---|---|
| Activa · recepción | Se crea la orden. Recepción puede corregir la sección de ingreso y evidencia. |
| Completada | El mecánico asignado guarda el diagnóstico y las refacciones. |
| Cancelada | El administrador cancela la orden; queda en histórico y libera la regla de ingreso diario. |

La salida que se captura al recibir el vehículo es una estimación. El diseño no registra una salida efectiva ni pagos porque no forman parte del alcance acordado.

## Seguridad y persistencia

- El backend verifica membresía activa y rol en cada operación, además del taller, vehículo y cliente.
- Los adjuntos quedan en la base de datos y se sirven solo a usuarios autorizados del taller.
- Las imágenes y escaneos se limitan a 5 MB cada uno. Se aceptan JPG, PNG, WebP y PDF para el documento firmado.
- El folio usa contador atómico por taller. La regla diaria se respalda con una restricción única parcial que excluye órdenes canceladas.
- El nuevo rol mecánico no se fusiona con el rol técnico.

## Validación pendiente

- Compilación del frontend y sintaxis del backend.
- Inicio de API para confirmar creación automática de tablas y migración no destructiva sobre la base local.
- Revisión manual de autorización, folios, duplicados, adjuntos e impresión con una cuenta por rol.
- No se agregan ni ejecutan pruebas automatizadas sin solicitud expresa.
