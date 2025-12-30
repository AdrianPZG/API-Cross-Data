from google.cloud import bigquery

# Configuración
PROJECT_ID = "gastos-de-viaje-479418"
DATASET_ID = "gastos_de_viaje"

def clean_child_tables():
    client = bigquery.Client(project=PROJECT_ID)
    dataset_ref = f"{PROJECT_ID}.{DATASET_ID}"
    
    print(f"🔍 Buscando tablas en {dataset_ref}...")
    tables = list(client.list_tables(DATASET_ID))
    
    deleted_count = 0
    
    for table in tables:
        # Borrar TODAS las tablas sin excepción
        full_table_id = f"{dataset_ref}.{table.table_id}"
        print(f"🗑️ Borrando tabla: {table.table_id}")
        client.delete_table(full_table_id, not_found_ok=True)
        deleted_count += 1
            
    if deleted_count == 0:
        print("✨ El dataset ya estaba vacío.")
    else:
        print(f"✅ Se borraron {deleted_count} tablas. Dataset limpio.")

if __name__ == "__main__":
    clean_child_tables()
