from google.cloud import bigquery
import os

# Configuración
PROJECT_ID = 'pas-gtac'
DATASET_ID = 'solserv_prod'

def inspect_relationships():
    client = bigquery.Client(project=PROJECT_ID)
    
    # Vamos a buscar tablas que parezcan tener relaciones
    # Buscamos tablas que empiecen con 'cat_' (catálogos) y otras que puedan usarlos
    print("Buscando tablas en BigQuery...")
    tables = list(client.list_tables(DATASET_ID))
    table_names = [t.table_id for t in tables]
    
    # Ejemplo probable: 'solicitudes' y 'cat_estatus_solicitud' o similar
    # O 'usuarios' y 'cat_rol'
    
    potential_pairs = []
    
    if 'solicitudes' in table_names:
        print("\n--- Analizando tabla 'solicitudes' ---")
        table = client.get_table(f"{PROJECT_ID}.{DATASET_ID}.solicitudes")
        for schema_field in table.schema:
            print(f"Columna: {schema_field.name} ({schema_field.field_type})")
            
    elif 'usuarios' in table_names:
        print("\n--- Analizando tabla 'usuarios' ---")
        table = client.get_table(f"{PROJECT_ID}.{DATASET_ID}.usuarios")
        for schema_field in table.schema:
            print(f"Columna: {schema_field.name} ({schema_field.field_type})")
            
    else:
        # Si no atinamos al nombre, listamos las primeras 5 para ver qué hay
        print("\nListando primeras 5 tablas para encontrar un ejemplo:")
        for t in table_names[:5]:
            print(f"- {t}")
            table = client.get_table(f"{PROJECT_ID}.{DATASET_ID}.{t}")
            cols = [f.name for f in table.schema]
            print(f"  Columnas: {cols}")

if __name__ == "__main__":
    inspect_relationships()
