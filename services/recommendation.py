from fastapi import FastAPI 

app = FastAPI()
@app.get("/health")

def get_health():
    return {
    "service": "recommendation-service",
    "status": "healthy"
    }

@app.get("/recommendations")    

def get_recommendations():
    return {
    "products": ["Laptop", "Keyboard", "Mouse"]
    }