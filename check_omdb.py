import json
import os
import requests
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("OMDB_API_KEY")

params = {
    "apikey": api_key,
    "t": "Guardians of the Galaxy Vol. 2",
    "y": "2017",
    "type": "movie",
}
resp = requests.get("https://www.omdbapi.com/", params=params, timeout=10)
print("HTTP status:", resp.status_code)
data = resp.json()
print(json.dumps(data, indent=2))
print("Parsed ->", {
    "Response": data.get("Response"),
    "imdbID": data.get("imdbID"),
    "Director": data.get("Director"),
    "BoxOffice": data.get("BoxOffice"),
    "Plot_len": len(data.get("Plot") or ""),
})