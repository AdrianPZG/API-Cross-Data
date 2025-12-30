from google.cloud import bigquery

PROJECT_ID = "gastos-de-viaje-479418"
DATASET_ID = "gastos_de_viaje"

def clean_tables():
    client = bigquery.Client(project=PROJECT_ID)
    dataset_ref = f"{PROJECT_ID}.{DATASET_ID}"
    
    print(f"🗑️ Iniciando limpieza TOTAL en {dataset_ref}...")
    
    tables = list(client.list_tables(DATASET_ID))
    
    if not tables:
        print("   No hay tablas para eliminar.")
    
    for table in tables:
        table_id = f"{PROJECT_ID}.{DATASET_ID}.{table.table_id}"
        try:
            client.delete_table(table_id, not_found_ok=True)
            print(f"✅ Tabla eliminada: {table.table_id}")
        except Exception as e:
            print(f"❌ Error al eliminar {table.table_id}: {e}")

    print("✨ Limpieza completada. Las tablas han sido eliminadas.")
    print("ℹ️ Ejecuta 'create_tables_gastos.py' para volver a crearlas vacías.")

if __name__ == "__main__":
    clean_tables()
