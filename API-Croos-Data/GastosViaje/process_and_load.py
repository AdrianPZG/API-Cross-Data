import json
import os
from datetime import datetime
from collections import defaultdict
from google.cloud import bigquery
from google.api_core.exceptions import NotFound

PROJECT_ID = "gastos-de-viaje-479418"
DATASET_ID = "gastos_de_viaje"

# Usar ruta absoluta basada en la ubicación del script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE = os.path.join(SCRIPT_DIR, "gastos_detalle.jsonl")

# Esquemas explícitos para evitar errores de autodeteción (INT64 vs STRING)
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

def parse_date(date_str):
    if not date_str:
        return None
    try:
        # Intentar formato ISO completo
        return datetime.fromisoformat(date_str.replace("Z", "+00:00")).date()
    except:
        try:
            # Intentar solo fecha YYYY-MM-DD
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except:
            return None

def process_and_load(input_file_path):
    client = bigquery.Client(project=PROJECT_ID)
    dataset_ref = f"{PROJECT_ID}.{DATASET_ID}"
    
    users_buffer = {}
    cc_buffer = {}
    gastos_rows = []
    # Buffers para tablas dinámicas: {table_name: [rows]}
    dynamic_tables_buffer = defaultdict(list)
    
    print(f"🚀 Iniciando procesamiento inteligente desde {input_file_path}...")
    
    try:
        with open(input_file_path, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    record = json.loads(line)
                    
                    # --- 1. Procesar Dimensiones Estándar (Users / Cost Centers) ---
                    # (Igual que antes)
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

                    # --- 2. Procesar Gasto Principal (Fact Table) ---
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
                        "data": record, # Pasamos el dict, BigQuery Client lo serializa si el esquema es JSON
                        "created_at": datetime.now().isoformat()
                    }
                    gastos_rows.append(gasto_row)
                    
                    # --- 3. AUTO-DESCUBRIMIENTO DE TABLAS HIJAS ---
                    # Buscamos listas de objetos dentro del reporte
                    expense_id = record.get('id')
                    if expense_id:
                        for key, value in record.items():
                            # Si es una lista y tiene contenido y son diccionarios
                            if isinstance(value, list) and value and isinstance(value[0], dict):
                                table_name = f"gastos_{key}" # Ej: gastos_vouchers
                                
                                for item in value:
                                    # Aplanar y limpiar el item para que sea insertable
                                    # Agregamos el ID del padre para relacionar
                                    item_copy = item.copy()
                                    item_copy['expense_id'] = expense_id 
                                    item_copy['updated_at'] = datetime.now().isoformat()
                                    
                                    # Convertir dicts anidados a JSON string (BigQuery no soporta dicts anidados fácil sin RECORD)
                                    # Para simplificar la "Auto-Creación", convertimos sub-objetos a JSON string
                                    final_item = {}
                                    for k, v in item_copy.items():
                                        if isinstance(v, (dict, list)):
                                            final_item[k] = json.dumps(v)
                                        else:
                                            final_item[k] = v
                                            
                                    dynamic_tables_buffer[table_name].append(final_item)

                except json.JSONDecodeError:
                    print("⚠️ Error al decodificar una línea JSON")
                    continue
                    
    except FileNotFoundError:
        print(f"❌ Archivo no encontrado: {input_file_path}")
        return

    print(f"📦 Resumen de Extracción:")
    print(f"   - Usuarios únicos: {len(users_buffer)}")
    print(f"   - Centros Costos únicos: {len(cc_buffer)}")
    print(f"   - Gastos a insertar: {len(gastos_rows)}")
    for tbl, rows in dynamic_tables_buffer.items():
        print(f"   - {tbl}: {len(rows)} registros detectados (Auto-Discovery)")
    
    # --- CARGA A BIGQUERY ---
    
    # 1. Dimensiones Estándar
    upload_dim(client, f"{dataset_ref}.dim_users", list(users_buffer.values()), "id", SCHEMA_USERS)
    upload_dim(client, f"{dataset_ref}.dim_cost_centers", list(cc_buffer.values()), "id", SCHEMA_CC)
    
    # 2. Gasto Principal
    if gastos_rows:
        # Usamos MERGE también para la tabla principal para evitar duplicados si se corre 2 veces
        upload_dim(client, f"{dataset_ref}.gastos_particulares", gastos_rows, "id") 
    
    # 3. Tablas Dinámicas (Auto-Created)
    for table_name, rows in dynamic_tables_buffer.items():
        full_table_id = f"{dataset_ref}.{table_name}"
        # Usamos 'id' como llave si existe, si no, usamos 'expense_id' (aunque esto último no es ideal para unicidad de fila)
        # Asumiremos que las tablas hijas tienen 'id' propio (vouchers, extended_fields lo tienen).
        # Si no tienen id, generamos uno compuesto o usamos insert simple.
        
        # Verificamos si los items tienen 'id'
        has_id = all('id' in r for r in rows)
        key_field = "id" if has_id else None
        
        if key_field:
            upload_dynamic_table(client, full_table_id, rows, key_field)
        else:
            print(f"⚠️ Tabla {table_name} no tiene campo 'id' único. Saltando MERGE (Se requeriría lógica custom).")

def infer_schema(rows):
    """Infiere esquema de BigQuery a partir de una lista de diccionarios."""
    if not rows:
        return []
    
    # Muestrear las primeras filas para detectar tipos
    sample = rows[0] 
    schema = []
    for key, value in sample.items():
        field_type = "STRING" # Default
        mode = "NULLABLE"
        
        if isinstance(value, bool):
            field_type = "BOOLEAN"
        elif isinstance(value, int):
            field_type = "INT64"
        elif isinstance(value, float):
            field_type = "FLOAT64"
        elif isinstance(value, dict):
            field_type = "JSON" # Si es dict, mejor usar JSON
        elif isinstance(value, str):
            # Intentar detectar fecha/hora ISO
            # Ej: 2025-11-26T16:52:12.000+00:00
            if "T" in value and ":" in value:
                try:
                    # Validación simple
                    datetime.fromisoformat(value.replace("Z", "+00:00"))
                    field_type = "TIMESTAMP"
                except:
                    pass
        
        schema.append(bigquery.SchemaField(key, field_type, mode=mode))
    return schema

def upload_dynamic_table(client, table_id, rows, key_field):
    """
    Wrapper para tablas dinámicas.
    """
    # upload_dim ya maneja la creación si no existe
    upload_dim(client, table_id, rows, key_field)

def upload_dim(client, table_id, rows, key_field, schema=None):
    """
    Sube datos a una tabla dimensión usando MERGE.
    1. Obtiene/Crea esquema.
    2. Usa ESE esquema para la tabla temporal (evita mismatch de tipos).
    3. Ejecuta MERGE.
    """
    if not rows:
        return

    table_name = table_id.split('.')[-1]
    
    # 0. Obtener esquema definitivo (Existente o Inferido)
    target_schema = schema
    try:
        table = client.get_table(table_id)
        target_schema = table.schema
    except NotFound:
        print(f"✨ Tabla {table_name} no existe. Creándola automáticamente...")
        if not target_schema:
            target_schema = infer_schema(rows)
            
        table = bigquery.Table(table_id, schema=target_schema)
        try:
            client.create_table(table)
            print(f"✅ Tabla {table_name} creada exitosamente.")
        except Exception as e:
            print(f"❌ Error creando tabla {table_name}: {e}")
            return

    # 1. Cargar a tabla temporal USANDO EL ESQUEMA DEL TARGET
    temp_table_id = f"{table_id}_temp_{int(datetime.now().timestamp())}"
    
    job_config = bigquery.LoadJobConfig(
        write_disposition="WRITE_TRUNCATE",
        schema=target_schema # <--- CLAVE: Forzar el mismo esquema
    )
        
    try:
        job = client.load_table_from_json(rows, temp_table_id, job_config=job_config)
        job.result() # Esperar
        
        # 2. Ejecutar MERGE
        fields = [f.name for f in target_schema] # Usar campos del esquema, no del row (por si faltan)
        # Pero solo podemos insertar campos que vengan en el row.
        # Mejor intersección:
        row_keys = rows[0].keys()
        valid_fields = [f for f in fields if f in row_keys]
        
        update_set = ", ".join([f"T.{f} = S.{f}" for f in valid_fields if f != key_field])
        insert_cols = ", ".join(valid_fields)
        insert_vals = ", ".join([f"S.{f}" for f in valid_fields])
        
        query = f"""
        MERGE `{table_id}` T
        USING `{temp_table_id}` S
        ON T.{key_field} = S.{key_field}
        WHEN MATCHED THEN
          UPDATE SET {update_set}
        WHEN NOT MATCHED THEN
          INSERT ({insert_cols}) VALUES ({insert_vals})
        """
        
        client.query(query).result()
        print(f"✅ Tabla {table_name} actualizada ({len(rows)} registros procesados).")
        
    except Exception as e:
        print(f"❌ Error en proceso de carga de {table_name}: {e}")
    
    finally:
        client.delete_table(temp_table_id, not_found_ok=True)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-file", help="Ruta al archivo .jsonl a procesar")
    args = parser.parse_args()
    
    file_to_process = args.input_file if args.input_file else INPUT_FILE
    process_and_load(file_to_process)
