import argparse
import requests
import json
import time
import os


# Credenciales
USERNAME = "pk_yL17eVCnfglMge7U"
PASSWORD = "sk_G2PIK9GPAIhSZacbZnCOu1kWO4q34rcZ"

# Configuración
BASE_URL = "https://apiv2-staging.gastosdeviaje.mx/integration/api/2.0"
ENDPOINT_LIST = f"{BASE_URL}/expenses"

# Configuración por defecto
OUTPUT_FILE_GENERAL = "gastos_general.jsonl"
OUTPUT_FILE_DETALLE = "gastos_detalle.jsonl"
PAGE_SIZE = 100
MAX_RECORDS = None 

def get_auth():
    return (USERNAME, PASSWORD)

def fetch_detail(expense_id, auth):
    """Obtiene el detalle completo de un reporte."""
    url = f"{ENDPOINT_LIST}/{expense_id}"
    try:
        r = requests.get(url, auth=auth, timeout=30)
        if r.status_code == 200:
            return r.json()
        else:
            print(f"Error detalle {expense_id}: {r.status_code}")
            return None
    except Exception as e:
        print(f"Excepción detalle {expense_id}: {e}")
        return None

def main():
    parser = argparse.ArgumentParser(description="Descarga gastos de viaje.")
    parser.add_argument("--start-date", help="Fecha inicio (YYYY-MM-DD)")
    parser.add_argument("--end-date", help="Fecha fin (YYYY-MM-DD)")
    args = parser.parse_args()

    print("=== INICIANDO EXTRACCIÓN GASTOS DE VIAJE (LOCAL) ===")
    auth = get_auth()
    
    # Ajustar nombres de archivo si hay fechas
    suffix = ""
    if args.start_date:
        suffix = f"_{args.start_date}"
    if args.end_date:
        suffix += f"_{args.end_date}"
    
    file_general = f"gastos_general{suffix}.jsonl"
    file_detalle = f"gastos_detalle{suffix}.jsonl"
    
    # Limpiar archivos de salida si existen
    if os.path.exists(file_general):
        os.remove(file_general)
    if os.path.exists(file_detalle):
        os.remove(file_detalle)
        
    page = 0
    total_processed = 0
    has_more = True
    
    while has_more:
        print(f"Procesando página {page} (Size: {PAGE_SIZE})...")
        
        params = {
            "page": page,
            "pageSize": PAGE_SIZE
        }
        
        # Agregar filtros de fecha si existen
        if args.start_date:
            params["startDate"] = args.start_date
        if args.end_date:
            params["endDate"] = args.end_date
            
        print(f"   Params: {params}")
        
        try:
            r = requests.get(ENDPOINT_LIST, auth=auth, params=params, timeout=30)
            
            if r.status_code == 200:
                data = r.json()
            
                items = data.get("data", [])
                
                if not items:
                    print("No hay más items. Fin del proceso.")
                    has_more = False
                    break
                
                print(f"   -> Encontrados {len(items)} reportes. Guardando general y descargando detalles...")
                
                # Abrimos ambos archivos en modo 'append'
                with open(file_general, "a", encoding="utf-8") as f_gen, \
                     open(file_detalle, "a", encoding="utf-8") as f_det:
                    
                    for item in items:
                        # --- FILTRO CLIENT-SIDE (Seguridad) ---
                        # La API parece no ser estricta, así que filtramos aquí también.
                        if args.start_date or args.end_date:
                            item_date_str = item.get("start_date")
                            if not item_date_str:
                                continue # Si no tiene fecha, lo saltamos por seguridad
                                
                            # Comparación simple de cadenas YYYY-MM-DD funciona bien
                            if args.start_date and item_date_str < args.start_date:
                                continue
                            if args.end_date and item_date_str > args.end_date:
                                continue
                        
                        # 1. Guardar el registro GENERAL
                        json.dump(item, f_gen, ensure_ascii=False)
                        f_gen.write("\n")
                        
                        # 2. Obtener ID y descargar DETALLE
                        expense_id = item.get("id")
                        if expense_id:
                            detail = fetch_detail(expense_id, auth)
                            
                            if detail:
                                # Guardar el registro DETALLADO
                                json.dump(detail, f_det, ensure_ascii=False)
                                f_det.write("\n")
                                total_processed += 1
                                
                                if MAX_RECORDS and total_processed >= MAX_RECORDS:
                                    print(f"🛑 Límite de {MAX_RECORDS} registros alcanzado.")
                                    has_more = False
                                    break
                        else:
                            print(" Item sin ID encontrado.")
            
                page += 1
                
                # Si has_more se puso en False dentro del bucle for, salimos del while también
                if not has_more:
                    break
                
            else:
                print(f"Error en página {page}: {r.status_code} - {r.text}")
                has_more = False
                
        except Exception as e:
            print(f"Excepción fatal en página {page}: {e}")
            has_more = False
            
    print(f"\n=== PROCESO FINALIZADO ===")
    print(f"General guardado en: '{file_general}'")
    print(f"Detalle guardado en: '{file_detalle}'")
    print(f"Total reportes procesados: {total_processed}")

if __name__ == "__main__":
    main()
