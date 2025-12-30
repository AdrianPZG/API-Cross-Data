import os
import mysql.connector
import pandas as pd
from google.cloud import bigquery
from google.oauth2 import service_account
from mysql.connector import Error
import shutil
from datetime import datetime

MYSQL_CONFIG = {
    'user': 'gcp',
    'password': '_,q5Qr#;<bKc$6n',
    'host': '35.230.36.49',
    'port': 2223,
    'database': 'solserv_prod',
    'raise_on_warnings': True
}

GCP_CREDENTIALS_PATH = None 
PROJECT_ID = 'pas-gtac'
DATASET_ID = 'solserv_prod'

TEMP_DIR = '/tmp/temp_dump_data'

def get_db_connection():
    try:
        connection = mysql.connector.connect(**MYSQL_CONFIG)
        if connection.is_connected():
            return connection
    except Error as e:
        print(f"Error connecting to MySQL: {e}")
        return None

def get_bq_client():
    try:
        if GCP_CREDENTIALS_PATH and os.path.exists(GCP_CREDENTIALS_PATH):
            credentials = service_account.Credentials.from_service_account_file(GCP_CREDENTIALS_PATH)
            return bigquery.Client(credentials=credentials, project=credentials.project_id)
        else:
            return bigquery.Client(project=PROJECT_ID)
    except Exception as e:
        print(f"Error initializing BigQuery client: {e}")
        return None

def extract_and_upload():
    if os.path.exists(TEMP_DIR):
        shutil.rmtree(TEMP_DIR)
    os.makedirs(TEMP_DIR)

    conn = get_db_connection()
    bq_client = get_bq_client()

    if not conn or not bq_client:
        return

    dataset_ref = bq_client.dataset(DATASET_ID)
    
    bq_client.delete_dataset(dataset_ref, delete_contents=True, not_found_ok=True)

    dataset = bigquery.Dataset(dataset_ref)
    dataset.location = "US" 
    bq_client.create_dataset(dataset)

    cursor = conn.cursor()
    
    cursor.execute("SHOW TABLES")
    tables = [row[0] for row in cursor.fetchall()]

    tables_processed = []

    for table_name in tables:
        try:
            query = f"SELECT * FROM {table_name}"
            df = pd.read_sql(query, conn)
            
            parquet_path = os.path.join(TEMP_DIR, f"{table_name}.parquet")
            df.to_parquet(parquet_path, index=False)

            dataset_ref = bq_client.dataset(DATASET_ID)
            table_ref = dataset_ref.table(table_name)
            
            job_config = bigquery.LoadJobConfig(
                source_format=bigquery.SourceFormat.PARQUET,
                write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
                autodetect=True,
            )

            with open(parquet_path, "rb") as source_file:
                job = bq_client.load_table_from_file(source_file, table_ref, job_config=job_config)

            job.result()
            
            tables_processed.append(table_name)

            os.remove(parquet_path)

        except Exception as e:
            print(f"Error processing table {table_name}: {e}")

    try:
        bq_tables = list(bq_client.list_tables(DATASET_ID))
        bq_table_ids = [t.table_id for t in bq_tables]
        
        for bq_table in bq_table_ids:
            if bq_table not in tables_processed:
                bq_client.delete_table(f"{PROJECT_ID}.{DATASET_ID}.{bq_table}", not_found_ok=True)
    except Exception as e:
        print(f"Error cleaning zombies: {e}")

    conn.close()
    if os.path.exists(TEMP_DIR):
        shutil.rmtree(TEMP_DIR)

def main(request):
    try:
        extract_and_upload()
        return "Process completed successfully", 200
    except Exception as e:
        return f"Error in process: {str(e)}", 500

if __name__ == "__main__":
    extract_and_upload()
