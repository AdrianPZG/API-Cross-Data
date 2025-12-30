import os
import json
import requests
import functions_framework
from google.cloud import bigquery
from google.api_core.exceptions import NotFound
from datetime import datetime, timedelta
from collections import defaultdict

PROJECT_ID = "gastos-de-viaje-479418"
DATASET_ID = "gastos_de_viaje"
USERNAME = "pk_yL17eVCnfglMge7U"
PASSWORD = "sk_G2PIK9GPAIhSZacbZnCOu1kWO4q34rcZ"
BASE_URL = "https://apiv2.gastosdeviaje.mx/integration/api/2.0"
ENDPOINT_LIST = f"{BASE_URL}/expenses"

SCHEMA_USERS = [
    bigquery.SchemaField("id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("full_name", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("external_id", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("active", "BOOLEAN", mode="NULLABLE"),
    bigquery.SchemaField("updated_at", "TIMESTAMP", mode="NULLABLE"),
]

SCHEMA_CC = [
    bigquery.SchemaField("id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("name", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("identifier", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("updated_at", "TIMESTAMP", mode="NULLABLE"),
]

def get_auth():
    return (USERNAME, PASSWORD)

def parse_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00")).date()
    except:
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except:
            return None

def fetch_detail(expense_id, auth):
    url = f"{ENDPOINT_LIST}/{expense_id}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    try:
        r = requests.get(url, auth=auth, headers=headers, timeout=30)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print(f"Error fetching detail {expense_id}: {e}")
    return None

def infer_schema(rows):
    if not rows:
        return []
    
    sample = rows[0] 
    schema = []
    for key, value in sample.items():
        field_type = "STRING"
        mode = "NULLABLE"
        
        if isinstance(value, bool):
            field_type = "BOOLEAN"
        elif isinstance(value, int):
            field_type = "INT64"
        elif isinstance(value, float):
            field_type = "FLOAT64"
        elif isinstance(value, dict):
            field_type = "JSON"
        elif isinstance(value, str):
            if "T" in value and ":" in value:
                try:
                    datetime.fromisoformat(value.replace("Z", "+00:00"))
                    field_type = "TIMESTAMP"
                except:
                    pass
        
        schema.append(bigquery.SchemaField(key, field_type, mode=mode))
    return schema

def upload_dynamic_table(client, table_id, rows, key_fields):
    upload_dim(client, table_id, rows, key_fields)

def upload_dim(client, table_id, rows, key_fields, schema=None):
    if not rows:
        return

    # Asegurar que key_fields sea una lista
    if isinstance(key_fields, str):
        key_fields = [key_fields]

    table_name = table_id.split('.')[-1]
    
    target_schema = schema
    try:
        table = client.get_table(table_id)
        target_schema = table.schema
    except NotFound:
        if not target_schema:
            target_schema = infer_schema(rows)
            
        table = bigquery.Table(table_id, schema=target_schema)
        try:
            client.create_table(table)
        except Exception as e:
            print(f"Error creating table {table_name}: {e}")
            return

    temp_table_id = f"{table_id}_temp_{int(datetime.now().timestamp())}"
    
    job_config = bigquery.LoadJobConfig(
        write_disposition="WRITE_TRUNCATE",
        schema=target_schema
    )
        
    try:
        job = client.load_table_from_json(rows, temp_table_id, job_config=job_config)
        job.result()
        
        fields = [f.name for f in target_schema]
        row_keys = rows[0].keys()
        valid_fields = [f for f in fields if f in row_keys]
        
        # Construir condición de MERGE compuesta (T.k1 = S.k1 AND T.k2 = S.k2)
        merge_condition = " AND ".join([f"T.{k} = S.{k}" for k in key_fields])
        
        # Update set excluye las llaves
        update_set = ", ".join([f"T.{f} = S.{f}" for f in valid_fields if f not in key_fields])
        insert_cols = ", ".join(valid_fields)
        insert_vals = ", ".join([f"S.{f}" for f in valid_fields])
        
        query = f"""
        MERGE `{table_id}` T
        USING `{temp_table_id}` S
        ON {merge_condition}
        WHEN MATCHED THEN
          UPDATE SET {update_set}
        WHEN NOT MATCHED THEN
          INSERT ({insert_cols}) VALUES ({insert_vals})
        """
        
        client.query(query).result()
        
    except Exception as e:
        print(f"Error loading {table_name}: {e}")
    
    finally:
        client.delete_table(temp_table_id, not_found_ok=True)

@functions_framework.http
def run_ingestion(request):
    request_json = request.get_json(silent=True)
    request_args = request.args

    yesterday = datetime.now() - timedelta(days=1)
    target_date = yesterday.strftime("%Y-%m-%d")
    
    if request_json and 'date' in request_json:
        target_date = request_json['date']
    elif request_args and 'date' in request_args:
        target_date = request_args['date']
        
    auth = get_auth()
    client = bigquery.Client(project=PROJECT_ID)
    dataset_ref = f"{PROJECT_ID}.{DATASET_ID}"
    
    users_buffer = {}
    cc_buffer = {}
    gastos_rows = []
    dynamic_tables_buffer = defaultdict(list)
    
    page = 0
    has_more = True
    total_processed = 0
    
    while has_more:
        params = {
            "page": page,
            "pageSize": 100,
            "startDate": target_date,
            "endDate": target_date
        }
        
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }
            print(f"DEBUG: Password termina en... {auth[1][-3:]}")
            r = requests.get(ENDPOINT_LIST, auth=auth, params=params, headers=headers, timeout=30)
            if r.status_code != 200:
                print(f"API Error: {r.status_code} - {r.text}")
                break
                
            data = r.json()
            items = data.get("data", [])
            
            if not items:
                print("No items found, breaking loop.")
                has_more = False
                break
                
            print(f"Page {page}: Found {len(items)} items.")
            
            for item in items:
                item_date_str = item.get("start_date")
                if not item_date_str:
                    continue
                    
                # Comparación de fechas
                # Si encontramos una fecha MENOR (más vieja), NO rompemos inmediatamente
                # porque la API podría traer datos desordenados en la misma página.
                # Solo ignoramos este registro y seguimos buscando en la página.
                if item_date_str < target_date:
                    continue 
                
                if item_date_str > target_date:
                    continue # Aún no llegamos a la fecha (si hubiera fechas futuras)
                    
                # Si es igual, PROCESAMOS
                expense_id = item.get("id")
                if not expense_id:
                    continue
                    
                record = fetch_detail(expense_id, auth)
                if not record:
                    continue
                
                user = record.get('user', {})
                if user and 'id' in user:
                    u_id = user['id']
                    ext_id = str(user.get('external_id')) if user.get('external_id') is not None else None
                    users_buffer[u_id] = {
                        "id": u_id,
                        "full_name": user.get('full_name'),
                        "external_id": ext_id,
                        "active": not user.get('inactive_date'),
                        "updated_at": datetime.now().isoformat()
                    }
                
                cc = record.get('cost_center', {})
                if cc and 'id' in cc:
                    cc_id = cc['id']
                    cc_buffer[cc_id] = {
                        "id": cc_id,
                        "name": cc.get('name'),
                        "identifier": cc.get('additional_identifier'),
                        "updated_at": datetime.now().isoformat()
                    }
                
                s_date = parse_date(record.get('start_date'))
                e_date = parse_date(record.get('end_date'))
                
                gasto_row = {
                    "id": record.get('id'),
                    "description": record.get('description'),
                    "total": record.get('total'),
                    "currency": record.get('currency'),
                    "start_date": s_date.isoformat() if s_date else None,
                    "end_date": e_date.isoformat() if e_date else None,
                    "status": record.get('status'),
                    "phase": record.get('phase'),
                    "user_id": user.get('id') if user else None,
                    "cost_center_id": cc.get('id') if cc else None,
                    "data": record,
                    "created_at": datetime.now().isoformat()
                }
                gastos_rows.append(gasto_row)
                
                for key, value in record.items():
                    if isinstance(value, list) and value and isinstance(value[0], dict):
                        # 1. Nombre de tabla LIMPIO (sin prefijo 'gastos_')
                        table_name = key 
                        
                        for sub_item in value:
                            item_copy = sub_item.copy()
                            item_copy['expense_id'] = expense_id 
                            item_copy['updated_at'] = datetime.now().isoformat()
                            
                            final_item = {}
                            for k, v in item_copy.items():
                                if isinstance(v, (dict, list)):
                                    final_item[k] = json.dumps(v)
                                else:
                                    final_item[k] = v
                                    
                            dynamic_tables_buffer[table_name].append(final_item)
                
                total_processed += 1
            
            # Lógica de parada inteligente:
            # Si en esta página TODOS los items eran más viejos que target_date, entonces sí paramos.
            # Si hubo al menos uno de la fecha o futuro, seguimos.
            page_dates = [i.get("start_date") for i in items if i.get("start_date")]
            if page_dates and all(d < target_date for d in page_dates):
                print(f"🛑 Todos los items de la página {page} son anteriores a {target_date}. Deteniendo.")
                has_more = False
                break
            
            if not has_more:
                break
            
            page += 1
            print(f"Moving to page {page}")
            
        except Exception as e:
            print(f"Loop Error: {e}")
            has_more = False
            break
            
    if users_buffer:
        upload_dim(client, f"{dataset_ref}.users", list(users_buffer.values()), ["id"], SCHEMA_USERS)
    if cc_buffer:
        upload_dim(client, f"{dataset_ref}.cost_centers", list(cc_buffer.values()), ["id"], SCHEMA_CC)
        
    if gastos_rows:
        upload_dim(client, f"{dataset_ref}.gastos_particulares", gastos_rows, ["id"])
        
        for table_name, rows in dynamic_tables_buffer.items():
            full_table_id = f"{dataset_ref}.{table_name}"
            
            # 2. Lógica de Llave Compuesta para evitar duplicados
            # Si el hijo tiene 'id', la llave es (expense_id, id). Si no, solo expense_id (append).
            has_child_id = all('id' in r for r in rows)
            
            if has_child_id:
                merge_keys = ["expense_id", "id"]
            else:
                # Si no hay ID único en el hijo, usamos expense_id como base, 
                # pero ojo: esto podría duplicar si hay múltiples hijos sin ID por gasto.
                # Para seguridad, si no hay ID, mejor no hacemos MERGE por ahora o definimos una estrategia.
                # Asumiremos que expense_id + id es lo estándar.
                merge_keys = ["expense_id"] 
            
            upload_dynamic_table(client, full_table_id, rows, merge_keys)

        return f"Success: {len(gastos_rows)} expenses loaded for {target_date}.", 200
    else:
        return f"No expenses found for {target_date}.", 200
