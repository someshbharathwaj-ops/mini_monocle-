from fastapi import FastAPI
import requests
from fastapi.exceptions import HTTPException


app = FastAPI()
@app.get("/health")

def get_health():
    return {
    "service": "order-service",
    "status": "healthy"
    }

@app.get("/order")
def get_order():
    try :
        payment = requests.get("http://localhost:8002/payment",timeout= 2)
        payment.raise_for_status()
        payment_data = payment.json()
        
    except (requests.exceptions.RequestException) :
        raise HTTPException(status_code = 503 , detail = "payment failed")   

    try:    
        recomendation = requests.get("http://localhost:8001~/recommendations",timeout=1)
        recomendation.raise_for_status()
        recommendation_data = recomendation.json()
        
         
    except (requests.exceptions.RequestException) :
        recommendation_data = []
         
            
    data = {"order_id":101,"payment_data":payment_data,"recommendation_data":recommendation_data}    
    return data 
     
    
@app.get("/dependencies")
def get_dependencies() :
    return {
    "service": "order-service",
    "dependencies": [
        {
            "name": "payment-service",
            "port": 8001,
            "timeout_ms": 2000,
            "retries": 0,
            "fallback": False,
            "critical": True,
            "usage_percentage":100

        },
        {
            "name": "recommendation-service",
            "port": 8002,
            "timeout_ms": 2000,
            "retries": 3,
            "fallback": True,
            "critical": False,
            "usage_percentage":80     
        }
    ]
}