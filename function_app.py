import azure.functions as func
import logging
import json
from datetime import datetime

app = func.FunctionApp()

TIEMPOS_MINIMOS = {
    1: 12.5,
    2: 24.0,
    3: 45.2
}

@app.route(route="anticheat", auth_level=func.AuthLevel.ANONYMOUS)
def validador_partidas(req: func.HttpRequest) -> func.HttpResponse:
    logging.info('Iniciando inspección de telemetría de partida...')

    # Protección adicional (payloads)
    try:
        req_body = req.get_json()
    except ValueError:
        logging.error("Payload rechazado: JSON inválido.")
        return func.HttpResponse(
            json.dumps({"error": "El cuerpo de la petición debe ser un JSON válido."}),
            mimetype="application/json",
            status_code=400
        )

    # Extracción y validación
    jugador = req_body.get('jugador')
    nivel = req_body.get('nivel')
    tiempo_segundos = req_body.get('tiempo_segundos')
    teclas_pulsadas = req_body.get('teclas_pulsadas', 0) # Por defecto 0 si no se envía

    # Verificar que no falten los campos obligatorios
    if not all([jugador, nivel, tiempo_segundos]):
         return func.HttpResponse(
            json.dumps({"error": "Faltan datos requeridos (jugador, nivel, tiempo_segundos)."}),
            mimetype="application/json",
            status_code=400
        )

    # Evitar tipo de datos incorrectos
    try:
        nivel = int(nivel)
        tiempo_segundos = float(tiempo_segundos)
        teclas_pulsadas = int(teclas_pulsadas)
    except ValueError:
         return func.HttpResponse(
            json.dumps({"error": "Tipos de datos incorrectos. Nivel/Teclas deben ser enteros, Tiempo debe ser numérico."}),
            mimetype="application/json",
            status_code=400
        )

    # Anti-cheat
    flags_sospecha = []

    # Validación de Speedhack o Teleport
    tiempo_minimo_permitido = TIEMPOS_MINIMOS.get(nivel, 10.0) # 10s por defecto si el nivel no está en el diccionario
    if tiempo_segundos < tiempo_minimo_permitido:
        flags_sospecha.append(f"Speedhack detectado: {tiempo_segundos}s es menor al récord humano de {tiempo_minimo_permitido}s.")

    #Validación de Macros (Actions Per Second)
    if tiempo_segundos > 0:
        teclas_por_segundo = teclas_pulsadas / tiempo_segundos
        if teclas_por_segundo > 18: # Más de 18 inputs por segundo suele ser inhumano
            flags_sospecha.append(f"Uso de Macro detectado: {teclas_por_segundo:.2f} pulsaciones por segundo.")
        elif teclas_por_segundo == 0:
            flags_sospecha.append("Partida bot: Completó el nivel sin pulsar teclas.")

    es_sospechoso = len(flags_sospecha) > 0

    # Documentación para base de datos (NoSQL)
    documento_bd = {
        "metadata": {
            "jugador": jugador,
            "nivel": nivel,
            "timestamp_ingreso": datetime.utcnow().isoformat() + "Z",
        },
        "estadisticas": {
            "tiempo_segundos": tiempo_segundos,
            "teclas_pulsadas": teclas_pulsadas,
            "aps": round(teclas_pulsadas / tiempo_segundos, 2) if tiempo_segundos > 0 else 0
        },
        "seguridad": {
            "estado_limpio": not es_sospechoso,
            "alertas": flags_sospecha
        }
    }

    # Logs
    if es_sospechoso:
        logging.warning(f"Jugador {jugador} marcado. Alertas: {flags_sospecha}")
        status = 202 # Accepted (pero requiere revisión)
    else:
        logging.info(f"Partida de {jugador} validada y lista para la Base de Datos.")
        status = 200 # OK

    # Retornamos el JSON con los headers correspondientes
    return func.HttpResponse(
        json.dumps(documento_bd),
        mimetype="application/json",
        status_code=status
    )