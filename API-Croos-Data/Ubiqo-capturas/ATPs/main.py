import functions_framework
import requests
import json
import os
import time
from datetime import datetime, timedelta
from google.cloud import bigquery

PROJECT_ID = "ubiquo-476117"
DATASET_ID = "gtac_ubiqo"
bq_client = bigquery.Client(project="ubiquo-476117")

BEARER_TOKEN = os.getenv("UBIQO_BEARER_TOKEN")
if not BEARER_TOKEN:
    raise ValueError("Falta UBIQO_BEARER_TOKEN")

FORMULARIO_IDS = [
    30816, 31999, 31243, 31250, 31252, 32048, 31623, 31920, 31212, 32217,
    31486, 31208, 31581, 30857, 31217, 31309, 31627, 32218, 31580, 31626,
    30559, 31401, 31090, 30591, 21889, 21553, 21007
]

NOMBRES_TABLA = {
    30816: "validacion_de_equipo",
    31999: "site_survey",
    31243: "actividades_extraordinarias",
    31250: "correctivo_fibra_optica",
    31252: "reporte_de_diesel",
    32048: "correctivo_cambio_de_equipo",
    31623: "recuperacion_sitio_vandalizado",
    31920: "emergencia_otros",
    31212: "emergencia_corte_de_fibra",
    32217: "ventana_de_mantenimiento",
    31486: "aire_acondicionado",
    31208: "acometida_de_datos_y_alarmas_hk",
    31581: "limpieza_a_sitio",
    30857: "sistemas_de_tierras",
    31217: "obra_civil",
    31309: "planta_de_cd",
    31627: "corriente_alterna",
    32218: "equipo_dwdm_gtac_clientes",
    31580: "sistema_contra_incendios",
    31626: "mantenimiento_generador",
    30559: "arranque_de_generador",
    31401: "recorrido_de_planta_externa",
    31090: "recorrido_de_quetzal",
    30591: "uso_de_vehiculo",
    21889: "mantenimiento_de_aire_acondicionado_proveedor",
    21553: "mantenimiento_generadores_proveedor",
    21007: "mantenimiento_correctivo_proveedor"
}

HEADERS = {"Authorization": f"Bearer {BEARER_TOKEN}"}
URL_ATP = "https://bi.ubiqo.net/v1/Capturas/Rango/Sabana"

@functions_framework.http
def ubiqo_atps_diario(request):
    ayer = datetime.now() - timedelta(days=0) # CAMBIO TEMPORAL: days=0 para probar hoy
    fecha = ayer.date()
    fecha_str = ayer.strftime("%Y%m%d")
    inicio = f"{fecha_str}000000"
    fin = f"{fecha_str}235959"

    total = 0
    print(f"ATPs → Descargando datos del {fecha}")

    for fid in FORMULARIO_IDS:
        tabla = NOMBRES_TABLA[fid]
        url = f"{URL_ATP}/{fid}/{inicio}/{fin}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=60)
            if r.status_code == 200:
                data = r.json()
                regs = data.get("Data", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
                if regs:
                    filas = [{"fecha": str(fecha), "datos": json.dumps(r, ensure_ascii=False)} for r in regs]
                    errors = bq_client.insert_rows_json(f"{PROJECT_ID}.{DATASET_ID}.{tabla}", filas)
                    if not errors:
                        print(f"{tabla.upper()} ({fid}) → +{len(regs)}")
                        total += len(regs)
                    else:
                        print(f"ERROR BQ {tabla.upper()} ({fid}): {errors}")
        except Exception as e:
            print(f"Error {fid}: {e}")
        time.sleep(0.25)

    print(f"ATPs COMPLETADO → {total} registros del {fecha}")
    return f"OK ATPs - {total} registros", 200

if __name__ == "__main__":
    ubiqo_atps_diario(None)