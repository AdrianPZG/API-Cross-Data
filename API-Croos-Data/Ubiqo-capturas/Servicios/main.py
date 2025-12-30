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

HEADERS = {"Authorization": f"Bearer {BEARER_TOKEN}"}
URL_SERVICIOS = "https://bi.ubiqo.net/odata/Servicios"

@functions_framework.http
def ubiqo_servicios_diario(request):
    ayer = datetime.now() - timedelta(days=0) # CAMBIO TEMPORAL: days=0 para probar hoy
    fecha = ayer.date()

    total = 0
    print(f"SERVICIOS → Descargando datos del {fecha}")

    try:
        filtro = f"FechaCreacion ge {fecha}T00:00:00Z and FechaCreacion le {fecha}T23:59:59Z"
        r = requests.get(f"{URL_SERVICIOS}?$filter={filtro}", headers=HEADERS, timeout=60)

        if r.status_code == 200:
            data = r.json()
            data = r.json()
            if isinstance(data, dict):
                servicios = data.get("value", [])
            elif isinstance(data, list):
                servicios = data
            else:
                servicios = []
            if servicios:
                filas = [{"fecha": str(fecha), "datos": json.dumps(s, ensure_ascii=False)} for s in servicios]
                errors = bq_client.insert_rows_json(f"{PROJECT_ID}.{DATASET_ID}.servicios", filas)
                if not errors:
                    print(f"SERVICIOS → +{len(servicios)} registros del {fecha}")
                    total = len(servicios)
                else:
                    print(f"ERROR BQ SERVICIOS: {errors}")
    except Exception as e:
        print(f"Error Servicios: {e}")

    print(f"SERVICIOS COMPLETADO → {total} registros del {fecha}")
    return f"OK Servicios - {total} registros", 200

if __name__ == "__main__":
    ubiqo_servicios_diario(None)