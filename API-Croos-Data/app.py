from flask import Flask, jsonify, request
import requests
import os
from datetime import datetime, timedelta
import time

app = Flask(__name__)

BEARER_TOKEN = os.getenv("UBIQO_BEARER_TOKEN", 
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1bmlxdWVfbmFtZSI6ImJhMjU0ODIwLTc5ZDctNGYxMS1iMWEwLTcwMTBlMmYxZWUwZiIsImh0dHA6Ly9zY2hlbWFzLm1pY3Jvc29mdC5jb20vd3MvMjAwOC8wNi9pZGVudGl0eS9jbGFpbXMvdXNlcmRhdGEiOiI1ODI0IiwibmJmIjoxNTY0NzgzOTQxLCJleHAiOjE4ODA0MDMxNDEsImlhdCI6MTU2NDc4Mzk0MX0.f2vEwAUNWo-jKfoLYWdM3_g2gbMRvTLblKr0ImNH_Ig")

FORMULARIO_IDS = [
    30816, 31999, 31243, 31250, 31252, 32048, 31623, 31920, 31212, 32217,
    31486, 31208, 31581, 30857, 31217, 31309, 31627, 32218, 31580, 31626,
    30559, 31401, 31090, 30591, 21889, 21553, 21007
]

HEADERS = {"Authorization": f"Bearer {BEARER_TOKEN}"}
BASE_URL = "https://bi.ubiqo.net/v1/Capturas/Rango/Sabana"


@app.route('/', methods=['GET'])
def descargar_atps_principal():

    fecha_param = request.args.get('fecha')
    ids_param = request.args.get('ids')

    if fecha_param:
        try:
            fecha_obj = datetime.strptime(fecha_param, "%Y-%m-%d")
        except ValueError:
            return jsonify({"error": "Fecha inválida. Usa YYYY-MM-DD"}), 400
    else:
        fecha_obj = datetime.now() - timedelta(days=1) # CAMBIO TEMPORAL: days=0 para probar hoy

    fecha_str = fecha_obj.strftime("%Y%m%d")
    fecha_inicio = f"{fecha_str}000000"
    fecha_fin = f"{fecha_str}235959"
    fecha_legible = fecha_obj.strftime("%Y-%m-%d")

    if ids_param:
        try:
            ids_seleccionados = [int(x.strip()) for x in ids_param.split(",")]
            ids_a_procesar = [id for id in ids_seleccionados if id in FORMULARIO_IDS]
            if not ids_a_procesar:
                return jsonify({"error": "Ningún ID válido"}), 400
        except ValueError:
            return jsonify({"error": "IDs deben ser números separados por comas"}), 400
    else:
        ids_a_procesar = FORMULARIO_IDS

    total_registros = 0
    errores = []
    detalle_formularios = {}
    todos_los_datos = []

    print(f"\nDescargando ATPs del {fecha_legible} - {len(ids_a_procesar)} formularios")

    for formulario_id in ids_a_procesar:
        url = f"{BASE_URL}/{formulario_id}/{fecha_inicio}/{fecha_fin}"
        try:
            response = requests.get(url, headers=HEADERS, timeout=30)
            if response.status_code == 200:
                data = response.json()
                registros = data.get("Data", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
                count = len(registros)
                total_registros += count
                if count > 0:
                    todos_los_datos.extend(registros)
                    detalle_formularios[formulario_id] = {"status": "ok", "registros": count}
                    print(f"  Success {formulario_id}: {count} registros")
                else:
                    detalle_formularios[formulario_id] = {"status": "sin_datos", "registros": 0}
                    print(f"  Info {formulario_id}: sin datos")
            else:
                detalle_formularios[formulario_id] = {"status": "error", "codigo": response.status_code}
                errores.append(formulario_id)
                print(f"  Error {formulario_id}: HTTP {response.status_code}")
        except Exception as e:
            detalle_formularios[formulario_id] = {"status": "error", "mensaje": str(e)}
            errores.append(formulario_id)
            print(f"  Error {formulario_id}: excepción")
        time.sleep(0.25)

    resumen = {
        "fecha": fecha_legible,
        "total_registros": len(todos_los_datos),
        "formularios_procesados": len(ids_a_procesar),
        "formularios_exitosos": len(ids_a_procesar) - len(errores),
        "formularios_con_error": len(errores),
        "ids_con_error": errores,
        "detalle_por_formulario": detalle_formularios,
        "data": todos_los_datos
    }

    print(f"\nDescarga completada → {len(todos_los_datos)} registros totales\n")
    status_code = 200 if not errores else (206 if todos_los_datos else 500)
    return jsonify(resumen), status_code


@app.route('/health')
def health():
    return jsonify({
        "status": "ok",
        "message": "API activa - usa la raíz para descargar ATPs",
        "timestamp": datetime.now().isoformat()
    })


if __name__ == '__main__':
    port = int(os.getenv("PORT", 5007))
    app.run(host='0.0.0.0', port=port, debug=False)