import requests
from datetime import datetime

USERNAME = "pk_yL17eVCnfglMge7U"
PASSWORD = "sk_G2PIK9GPAIhSZacbZnCOu1kWO4q34rcZ"
BASE_URL = "https://apiv2.gastosdeviaje.mx/integration/api/2.0"
ENDPOINT = f"{BASE_URL}/expenses"
TARGET_DATE = "2025-12-01"

def count_records():
    page = 0
    total_count = 0
    has_more = True
    
    print(f"🔍 Buscando registros para {TARGET_DATE} en PRODUCCIÓN...")
    
    while has_more:
        print(f"📄 Consultando página {page}...")
        try:
            response = requests.get(
                ENDPOINT,
                auth=(USERNAME, PASSWORD),
                params={"page": page, "pageSize": 100},
                headers={"User-Agent": "Mozilla/5.0"}
            )
            response.raise_for_status()
            data = response.json()
            items = data.get("items", [])
            
            if not items:
                print("⚠️ La página 0 devolvió una lista vacía. ¿Credenciales correctas?")
                break
                
            first_date = items[0].get('start_date')
            last_date = items[-1].get('start_date')
            print(f"   📅 Fechas en esta página: de {first_date} a {last_date}")

            for item in items:
                start_date = item.get("start_date")
                if not start_date:
                    continue
                    
                # Comparación
                if start_date == TARGET_DATE:
                    total_count += 1
                elif start_date < TARGET_DATE:
                    # Encontramos fecha más vieja, asumimos orden descendente y paramos
                    print(f"🛑 Encontrada fecha antigua ({start_date}). Deteniendo búsqueda.")
                    has_more = False
                    break
                # Si start_date > TARGET_DATE, seguimos buscando (son más nuevos)
            
            page += 1
            
        except Exception as e:
            print(f"❌ Error: {e}")
            break

    print(f"✅ Total de registros encontrados para {TARGET_DATE}: {total_count}")

if __name__ == "__main__":
    count_records()
