import azure.functions as func
import logging
import json
import hashlib
from datetime import datetime

app = func.FunctionApp()

# Diccionario de tiempos mínimos (récords)
TIEMPOS_MINIMOS = {
    1: 12.5,
    2: 24.0,
    3: 45.2
}

# Llave secreta del servidor (En producción, esto iría en variables de entorno ocultas)
SECRET_KEY = "mi_llave_secreta"

@app.route(route="anticheat", auth_level=func.AuthLevel.ANONYMOUS)
def validador_partidas(req: func.HttpRequest) -> func.HttpResponse:
    logging.info('Inspeccionando telemetría con Risk Score y Checksum...')

    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "JSON inválido."}),
            mimetype="application/json",
            status_code=400
        )

    # 1. EXTRACCIÓN
    jugador = req_body.get('jugador')
    nivel = req_body.get('nivel')
    tiempo_segundos = req_body.get('tiempo_segundos')
    teclas_pulsadas = req_body.get('teclas_pulsadas', 0)
    hash_cliente = req_body.get('hash_seguridad') # Nuevo campo obligatorio

    if not all([jugador, nivel, tiempo_segundos, hash_cliente]):
         return func.HttpResponse(
            json.dumps({"error": "Faltan datos. El hash_seguridad es obligatorio."}),
            mimetype="application/json",
            status_code=400
        )

    try:
        nivel = int(nivel)
        tiempo_segundos = float(tiempo_segundos)
        teclas_pulsadas = int(teclas_pulsadas)
    except ValueError:
         return func.HttpResponse(
            json.dumps({"error": "Tipos de datos incorrectos."}),
            mimetype="application/json",
            status_code=400
        )

    risk_score = 0
    alertas = []

    # 2. SELLO DE INTEGRIDAD (CHECKSUM)
    # El servidor une los datos y la llave secreta para crear su propia firma
    string_a_hashear = f"{jugador}{nivel}{tiempo_segundos}{SECRET_KEY}"
    hash_servidor = hashlib.sha256(string_a_hashear.encode()).hexdigest()

    if hash_cliente != hash_servidor:
        risk_score += 100
        alertas.append(f"Firma alterada. Posible inyección de datos. (Debug Hash esperado: {hash_servidor})")

    # 3. EVALUACIÓN DE SPEEDHACK
    tiempo_minimo = TIEMPOS_MINIMOS.get(nivel, 10.0)
    if tiempo_segundos < tiempo_minimo:
        diferencia = tiempo_minimo - tiempo_segundos
        # Mientras más irreal sea el tiempo, más puntos de riesgo suma
        risk_score += 40 + int(diferencia * 2) 
        alertas.append(f"Speedhack detectado. {tiempo_segundos}s es imposible.")

    # 4. EVALUACIÓN DE MACROS (APS)
    if tiempo_segundos > 0:
        aps = teclas_pulsadas / tiempo_segundos
        if aps > 18:
            risk_score += 30
            alertas.append(f"Uso de Macro. Demasiadas pulsaciones ({aps:.1f}/s).")
        elif aps == 0:
            risk_score += 50
            alertas.append("Comportamiento Bot (0 teclas pulsadas).")

    # 5. RESOLUCIÓN LÓGICA DE ESTADO
    estado_final = "aprobado"
    status_http = 200

    if risk_score >= 100:
        estado_final = "baneado"
        status_http = 202
    elif risk_score >= 40:
        estado_final = "en_revision"
        status_http = 202

    # 6. DOCUMENTO FINAL PARA BASE DE DATOS
    documento_bd = {
        "metadata": {
            "jugador": jugador,
            "nivel": nivel,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "integridad_verificada": hash_cliente == hash_servidor
        },
        "estadisticas": {
            "tiempo_segundos": tiempo_segundos,
            "teclas_pulsadas": teclas_pulsadas
        },
        "seguridad": {
            "risk_score": risk_score,
            "estado_cuenta": estado_final,
            "alertas": alertas
        }
    }

    return func.HttpResponse(
        json.dumps(documento_bd),
        mimetype="application/json",
        status_code=status_http
    )