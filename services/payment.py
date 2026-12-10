from fastapi import FastAPI

app = FastAPI()
@app.get("/health")

def get_health():
    return {
    "service": "payment-service",
    "status": "healthy"
     }
       

@app.get("/payment")

def get_payment():
    return {   
    "payment_status": "success",
    "amount": 500
     }