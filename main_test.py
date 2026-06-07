from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== ТЕСТОВЫЙ ЭНДПОИНТ РЕГИСТРАЦИИ =====
@app.post("/master-register")
def master_register(data: dict):
    name = data.get("name")
    phone = data.get("phone")
    email = data.get("email")
    password = data.get("password")
    
    if not name or not phone or not email or not password:
        return {"error": "Заполните все поля"}
    
    return {"success": True, "message": f"Мастер {name} зарегистрирован"}

@app.get("/")
def root():
    return {"status": "ok"}

@app.get("/masters")
def get_masters():
    return [{"id": "1", "name": "Анна"}]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
