import requests
import pandas as pd
from datetime import datetime
import os

API_KEY = os.getenv("OPENWEATHER_API_KEY", "93f3c3b11bb37919b6d493f25809579c")
CITY = os.getenv("OPENWEATHER_CITY", "Hanoi")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FILE_PATH = os.path.join(SCRIPT_DIR, "openweather_data.csv")
CSV_COLUMNS = [
    "time",
    "temperature_c",
    "pressure_hpa",
    "humidity_percent",
    "temp",
    "pressure",
    "humidity",
    "weather",
]


def fetch_record():
    url = (
        "https://api.openweathermap.org/data/2.5/weather"
        f"?q={CITY}&appid={API_KEY}&units=metric"
    )
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    data = response.json()
    main = data["main"]
    temperature_c = main["temp"]
    pressure_hpa = main["pressure"]
    humidity_percent = main["humidity"]

    return {
        "time": datetime.now(),
        "temperature_c": temperature_c,
        "pressure_hpa": pressure_hpa,
        "humidity_percent": humidity_percent,
        # Backward-compatible aliases for existing notebooks/files.
        "temp": temperature_c,
        "pressure": pressure_hpa,
        "humidity": humidity_percent,
        "weather": data["weather"][0]["main"],
    }


def append_record(record):
    df_new = pd.DataFrame([record], columns=CSV_COLUMNS)

    if not os.path.exists(FILE_PATH):
        df_new.to_csv(FILE_PATH, index=False)
        return

    df_existing = pd.read_csv(FILE_PATH)
    all_columns = list(dict.fromkeys([*CSV_COLUMNS, *df_existing.columns]))
    df_existing = df_existing.reindex(columns=all_columns)
    df_new = df_new.reindex(columns=all_columns)
    pd.concat([df_existing, df_new], ignore_index=True).to_csv(FILE_PATH, index=False)


def main():
    try:
        record = fetch_record()
        append_record(record)
        print("Saved:", record)
    except Exception as exc:
        print("Fetch failed:", exc)


if __name__ == "__main__":
    main()
