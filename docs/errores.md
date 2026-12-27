# Errores

REST: RFC 9457 (`type`, `title`, `status`, `detail`, `code`). WebSocket: `{"tipo":"error","code":"…","detail":"…"}`.

## CONVERSACION_NO_ENCONTRADA
404. No existe una conversación con ese id.

## DATOS_INVALIDOS
422. Algún parámetro o campo no cumple el formato (se indica cuál).

## RUTA_NO_ENCONTRADA
404. La ruta no existe.

## METODO_NO_PERMITIDO
405. Por ejemplo, `DELETE`: las conversaciones se anulan, no se borran.

## SOLICITUD_INVALIDA
Cualquier otro error de la petición.

## AUDIO_SIN_VOZ
WebSocket. Whisper no reconoció palabras en el audio.

## AUDIO_MUY_LARGO
WebSocket. El turno pasa de 30 segundos; el audio se descarta hasta el siguiente `fin_audio`.

## MENSAJE_INVALIDO
WebSocket. JSON mal formado, tipo desconocido, texto vacío o demasiado largo, audio antes de `inicio`.
Cinco seguidos cierran la conexión.

## OLLAMA_NO_DISPONIBLE
WebSocket. Ollama está apagado, falta el modelo o falló al generar.

## ERROR_INTERNO
500 o WebSocket. Error inesperado; el detalle queda en los registros de la API.
