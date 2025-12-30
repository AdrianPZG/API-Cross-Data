import json
import re
from datetime import datetime

def parse_custom_date(date_str):
    # Example: "16/12/2025 10:33:19 a. m. <span class=\"percent\">[139 s ago]</span>"
    # Remove HTML and extra text
    clean_str = re.sub(r'<.*?>', '', date_str)
    clean_str = re.sub(r'\[.*?\]', '', clean_str).strip()
    
    # Handle a. m. / p. m.
    clean_str = clean_str.replace('a. m.', 'AM').replace('p. m.', 'PM')
    
    # Parse
    try:
        dt = datetime.strptime(clean_str, '%d/%m/%Y %I:%M:%S %p')
        return dt.isoformat()
    except ValueError as e:
        print(f"Error parsing date: {date_str} -> {clean_str}")
        return None

def process_data(file_path):
    with open(file_path, 'r') as f:
        data = json.load(f)
    
    sensors = data.get('sensors', [])
    print(f"Found {len(sensors)} sensors.")
    
    for i, sensor in enumerate(sensors[:5]):
        print(f"--- Sensor {i} ---")
        print(f"Original Lastcheck: {sensor.get('lastcheck')}")
        parsed_date = parse_custom_date(sensor.get('lastcheck'))
        print(f"Parsed Lastcheck: {parsed_date}")

if __name__ == "__main__":
    process_data('/home/adrian/API-Croos-Data/PRTG/sample_data.json')
