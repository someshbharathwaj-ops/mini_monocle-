import os

import requests


def get_collection():
    url = os.getenv("ORDER_DEPENDENCIES_URL", "http://localhost:8000/dependencies")
    try:
        data = requests.get(url, timeout=3)
        data.raise_for_status()
        collection = data.json()
    except requests.exceptions.RequestException as exc:
        raise RuntimeError("unable to fetch the collection") from exc

    return collection
