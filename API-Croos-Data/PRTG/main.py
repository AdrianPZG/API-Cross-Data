import os
import json
import re
import requests
import pandas as pd
from google.cloud import bigquery
from datetime import datetime

API_URL = "http://192.168.19.180:443/api/table.json?content=sensors&output=json&columns=objid,probe,group,device,sensor,status,message,lastvalue,priority,favorite,lastcheck,tags&count=*&noraw=1&usecaption=true&apitoken=4UURN56PJLJ34RO7EXWOAERMN3XCWULPXOZBLDYIEA======"
PROJECT_ID = 'prtg-481416'
DATASET_ID = 'prtg_data'
TABLE_ID = 'sensors_history'

def parse_custom_date(date_str):
    if not date_str:
        return None
    
    clean_str = re.sub(r'<.*?>', '', str(date_str))
    clean_str = re.sub(r'\[.*?\]', '', clean_str).strip()
    clean_str = clean_str.replace('a. m.', 'AM').replace('p. m.', 'PM')
    
    try:
        dt = datetime.strptime(clean_str, '%d/%m/%Y %I:%M:%S %p')
        return dt
    except ValueError:
        return None

def fetch_prtg_data():
    response = requests.get(API_URL, timeout=60, verify=False)
    response.raise_for_status()
    data = response.json()
    return data.get('sensors', [])

def load_to_bigquery(rows):
    if not rows:
        return

    client = bigquery.Client(project=PROJECT_ID)
    dataset_ref = client.dataset(DATASET_ID)
    
    try:
        client.get_dataset(dataset_ref)
    except Exception:
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = "US"
        client.create_dataset(dataset)

    df = pd.DataFrame(rows)
    df['lastcheck'] = df['lastcheck'].apply(parse_custom_date)
    
    df['objid'] = pd.to_numeric(df['objid'], errors='coerce')
    df['priority'] = pd.to_numeric(df['priority'], errors='coerce')
    
    table_ref = dataset_ref.table(TABLE_ID)
    job_config = bigquery.LoadJobConfig(
        schema=[
            bigquery.SchemaField("objid", "INTEGER"),
            bigquery.SchemaField("probe", "STRING"),
            bigquery.SchemaField("group", "STRING"),
            bigquery.SchemaField("device", "STRING"),
            bigquery.SchemaField("sensor", "STRING"),
            bigquery.SchemaField("status", "STRING"),
            bigquery.SchemaField("message", "STRING"),
            bigquery.SchemaField("lastvalue", "STRING"),
            bigquery.SchemaField("priority", "INTEGER"),
            bigquery.SchemaField("favorite", "STRING"),
            bigquery.SchemaField("lastcheck", "TIMESTAMP"),
            bigquery.SchemaField("tags", "STRING"),
        ],
        write_disposition="WRITE_APPEND",
    )

    job = client.load_table_from_dataframe(df, table_ref, job_config=job_config)
    job.result()

def main(request):
    try:
        data = fetch_prtg_data()
        load_to_bigquery(data)
        return "Success", 200
    except Exception as e:
        return f"Error: {e}", 500

if __name__ == "__main__":
    main(None)
