import requests

def get_collection():
     try:
        data = requests.get("http://localhost:8000/dependencies",timeout=3)
        data.raise_for_status()
        collection = data.json()
    
     except (requests.exceptions.RequestException) :
         raise RuntimeError("unable to fetch the collection") 
          
     return collection 