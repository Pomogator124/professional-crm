from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime, timedelta
from uuid import uuid4
import sqlite3
import json
import hashlib
import os
from contextlib import contextmanager

app = FastAPI(title="Masters CRM Professional", version="2.0.0")

security = HTTPBasic()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class Service(BaseModel):
    id: str
    name: str
    duration_minutes: int
    price: int
    category: str = "Основные"
    description: Optional[str] = None

class BookingCreate(BaseModel):
    master_id: str
    service_id: str
    client_name: str
    client_phone: str
    client_email: Optional[str] = None
    datetime_start: str
    comment: Optional[str] = None

@contextmanager
def get_db():
    os.makedirs('data', exist_ok=True)
    conn = sqlite3.connect('data/masters.db')
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, hash_value: str) -> bool:
    return hash_password(password) == hash_value

def init_database():
    with get_db() as conn:
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS masters (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT UNIQUE NOT NULL,
                email TEXT,
                services TEXT,
                work_start TEXT DEFAULT '10:00',
                work_end TEXT DEFAULT '20:00',
                break_start TEXT DEFAULT '14:00',
                break_end TEXT DEFAULT '15:00',
                is_active INTEGER DEFAULT 1,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS clients (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT UNIQUE NOT NULL,
                email TEXT,
                birthday TEXT,
                total_visits INTEGER DEFAULT 0,
                total_spent INTEGER DEFAULT 0,
                bonus_points INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS services (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                duration_minutes INTEGER NOT NULL,
                price INTEGER NOT NULL,
                category TEXT DEFAULT 'Основные',
                description TEXT,
                is_active INTEGER DEFAULT 1
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS bookings (
                id TEXT PRIMARY KEY,
                master_id TEXT NOT NULL,
                service_id TEXT NOT NULL,
                client_id TEXT NOT NULL,
                datetime_start TEXT NOT NULL,
                datetime_end TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                price INTEGER NOT NULL,
                comment TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS master_schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                master_id TEXT NOT NULL,
                day_of_week INTEGER NOT NULL,
                is_working INTEGER DEFAULT 1,
                start_time TEXT DEFAULT '10:00',
                end_time TEXT DEFAULT '20:00',
                hours_json TEXT DEFAULT '[]',
                UNIQUE(master_id, day_of_week)
            )
        ''')
        
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bookings_master_date ON bookings(master_id, datetime_start)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bookings_client ON bookings(client_id)')
        
        cursor.execute("SELECT COUNT(*) FROM services")
        if cursor.fetchone()[0] == 0:
            demo_services = [
                ('s1', 'Маникюр классический', 60, 1500, 'Ногтевой сервис', ''),
                ('s2', 'Педикюр', 90, 2500, 'Ногтевой сервис', ''),
                ('s3', 'Покрытие гель-лак', 45, 1200, 'Ногтевой сервис', ''),
                ('s4', 'Наращивание ногтей', 120, 3500, 'Ногтевой сервис', ''),
                ('s5', 'Окрашивание бровей', 30, 800, 'Брови', ''),
                ('s6', 'Коррекция бровей', 30, 700, 'Брови', ''),
                ('s7', 'Массаж лица', 60, 2000, 'Уход', ''),
                ('s8', 'Чистка лица', 90, 3000, 'Уход', ''),
            ]
            cursor.executemany("INSERT INTO services (id, name, duration_minutes, price, category, description) VALUES (?, ?, ?, ?, ?, ?)", demo_services)
            
            demo_masters = [
                ('m1', 'Анна Смирнова', '+79001234567', 'anna@masters.ru', json.dumps(['s1','s2','s3','s4']), hash_password('123')),
                ('m2', 'Елена Козлова', '+79007654321', 'elena@masters.ru', json.dumps(['s3','s5','s6']), hash_password('123')),
            ]
            for m in demo_masters:
                cursor.execute("INSERT INTO masters (id, name, phone, email, services, password_hash) VALUES (?, ?, ?, ?, ?, ?)", m)
            
            for master_id in ['m1', 'm2']:
                for day in range(1, 8):
                    is_working = 1 if day <= 5 else 0
                    default_hours = json.dumps(['10:00','11:00','12:00','13:00','14:00','15:00','16:00','17:00','18:00','19:00','20:00']) if is_working else json.dumps([])
                    cursor.execute("INSERT INTO master_schedule (master_id, day_of_week, is_working, start_time, end_time, hours_json) VALUES (?, ?, ?, ?, ?, ?)", (master_id, day, is_working, '10:00', '20:00', default_hours))
        
        conn.commit()

init_database()

def get_or_create_client(name: str, phone: str, email: str = None) -> str:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM clients WHERE phone = ?", (phone,))
        row = cursor.fetchone()
        if row:
            return row['id']
        else:
            client_id = str(uuid4())
            cursor.execute("INSERT INTO clients (id, name, phone, email) VALUES (?, ?, ?, ?)", (client_id, name, phone, email))
            return client_id

@app.get("/")
def read_root():
    return {"app": "Masters CRM", "version": "2.0.0", "status": "online"}

@app.get("/services")
def get_services():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, duration_minutes, price, category, description FROM services WHERE is_active = 1")
        return [dict(row) for row in cursor.fetchall()]

@app.get("/masters")
def get_masters():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, phone, email, services, work_start, work_end, is_active FROM masters WHERE is_active = 1")
        rows = cursor.fetchall()
        result = []
        for row in rows:
            master = dict(row)
            master['services'] = json.loads(master['services']) if master['services'] else []
            result.append(master)
        return result

@app.get("/masters/{master_id}/schedule")
def get_master_schedule_by_date(master_id: str, date: str):
    dt = datetime.strptime(date, "%Y-%m-%d")
    day_of_week = dt.isoweekday()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT is_working, hours_json FROM master_schedule WHERE master_id = ? AND day_of_week = ?", (master_id, day_of_week))
        custom = cursor.fetchone()
        if not custom:
            is_working = 1 if day_of_week <= 5 else 0
            working_hours = ['10:00','11:00','12:00','13:00','14:00','15:00','16:00','17:00','18:00','19:00','20:00'] if is_working else []
        else:
            is_working = custom['is_working']
            working_hours = json.loads(custom['hours_json']) if custom['hours_json'] else []
        if not is_working or not working_hours:
            return {"master_id": master_id, "date": date, "is_day_off": True, "slots": []}
        cursor.execute("SELECT datetime_start, datetime_end FROM bookings WHERE master_id = ? AND date(datetime_start) = ? AND status IN ('pending', 'confirmed')", (master_id, date))
        bookings = cursor.fetchall()
        busy_slots = set()
        for booking in bookings:
            booking_start = datetime.fromisoformat(booking['datetime_start'])
            booking_end = datetime.fromisoformat(booking['datetime_end'])
            current_slot = booking_start
            while current_slot < booking_end:
                busy_slots.add(current_slot.strftime("%H:%M"))
                current_slot += timedelta(minutes=30)
        slots = [{"time": hour, "available": hour not in busy_slots, "is_break": False} for hour in working_hours]
        return {"master_id": master_id, "date": date, "is_day_off": False, "slots": slots}

@app.post("/bookings")
def create_booking(booking_data: BookingCreate):
    import re
    phone_clean = re.sub(r'\D', '', booking_data.client_phone)
    if len(phone_clean) < 10:
        raise HTTPException(status_code=400, detail="Неверный формат телефона")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, duration_minutes, price FROM services WHERE id = ?", (booking_data.service_id,))
        service = cursor.fetchone()
        if not service:
            raise HTTPException(status_code=404, detail="Услуга не найдена")
        start_time = datetime.fromisoformat(booking_data.datetime_start)
        end_time = start_time + timedelta(minutes=service['duration_minutes'])
        cursor.execute("SELECT id FROM bookings WHERE master_id = ? AND status IN ('pending', 'confirmed') AND datetime_start < ? AND datetime_end > ?", (booking_data.master_id, end_time.isoformat(), start_time.isoformat()))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Это время уже занято")
        client_id = get_or_create_client(booking_data.client_name, booking_data.client_phone, booking_data.client_email)
        booking_id = str(uuid4())
        cursor.execute("INSERT INTO bookings (id, master_id, service_id, client_id, datetime_start, datetime_end, price, comment) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (booking_id, booking_data.master_id, booking_data.service_id, client_id, booking_data.datetime_start, end_time.isoformat(), service['price'], booking_data.comment))
        cursor.execute("UPDATE clients SET total_visits = total_visits + 1, total_spent = total_spent + ? WHERE id = ?", (service['price'], client_id))
        conn.commit()
    return {"success": True, "booking_id": booking_id, "message": "Вы успешно записаны!"}

@app.post("/auth/login")
def login(credentials: HTTPBasicCredentials = Depends(security)):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, phone, email, password_hash FROM masters WHERE phone = ? AND is_active = 1", (credentials.username,))
        master = cursor.fetchone()
        if master and verify_password(credentials.password, master['password_hash']):
            return {"success": True, "master": {"id": master['id'], "name": master['name'], "phone": master['phone'], "email": master['email']}}
        raise HTTPException(status_code=401, detail="Неверный телефон или пароль")

@app.get("/master-bookings/{master_id}")
def get_master_bookings(master_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT b.id, c.name as client_name, c.phone as client_phone, b.datetime_start, b.status, s.name as service_name, s.price FROM bookings b JOIN services s ON b.service_id = s.id JOIN clients c ON b.client_id = c.id WHERE b.master_id = ? ORDER BY b.datetime_start DESC", (master_id,))
        return [dict(row) for row in cursor.fetchall()]

@app.put("/update-booking-status")
def update_booking_status(request_data: dict):
    booking_id = request_data.get("booking_id")
    new_status = request_data.get("status")
    if not booking_id or new_status not in ["confirmed", "completed", "cancelled"]:
        raise HTTPException(status_code=400, detail="Неверные данные")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE bookings SET status = ? WHERE id = ?", (new_status, booking_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Запись не найдена")
        conn.commit()
    return {"message": f"Статус обновлён на {new_status}"}

@app.get("/analytics/master/{master_id}")
def get_master_analytics(master_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as total_bookings, SUM(price) as total_revenue, AVG(price) as avg_check, COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed FROM bookings WHERE master_id = ? AND status != 'cancelled'", (master_id,))
        stats = cursor.fetchone()
        cursor.execute("SELECT s.name, COUNT(*) as count, SUM(b.price) as revenue FROM bookings b JOIN services s ON b.service_id = s.id WHERE b.master_id = ? AND b.status = 'completed' GROUP BY b.service_id ORDER BY count DESC LIMIT 5", (master_id,))
        popular = [dict(row) for row in cursor.fetchall()]
        return {"total_bookings": stats['total_bookings'] or 0, "total_revenue": stats['total_revenue'] or 0, "avg_check": round(stats['avg_check'] or 0, 2), "completion_rate": round((stats['completed'] or 0) / (stats['total_bookings'] or 1) * 100, 1), "popular_services": popular}

@app.get("/clients")
def get_all_clients():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, phone, email, total_visits, total_spent FROM clients ORDER BY total_spent DESC")
        return [dict(row) for row in cursor.fetchall()]

@app.get("/master-schedule/{master_id}")
def get_master_schedule(master_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT day_of_week, is_working, hours_json FROM master_schedule WHERE master_id = ?", (master_id,))
        rows = cursor.fetchall()
        if len(rows) == 0:
            return [{"day_of_week": d, "is_working": d <= 5, "hours": ['10:00','11:00','12:00','13:00','14:00','15:00','16:00','17:00','18:00','19:00','20:00'] if d <= 5 else []} for d in range(1, 8)]
        return [{"day_of_week": row['day_of_week'], "is_working": bool(row['is_working']), "hours": json.loads(row['hours_json']) if row['hours_json'] else []} for row in rows]

@app.post("/master-schedule")
def save_master_schedule(data: dict):
    master_id = data.get("master_id")
    schedule = data.get("schedule", [])
    if not master_id:
        raise HTTPException(status_code=400, detail="master_id обязателен")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM master_schedule WHERE master_id = ?", (master_id,))
        for item in schedule:
            hours_json = json.dumps(item.get('hours', []))
            cursor.execute("INSERT INTO master_schedule (master_id, day_of_week, is_working, start_time, end_time, hours_json) VALUES (?, ?, ?, ?, ?, ?)", (master_id, item['day_of_week'], 1 if item['is_working'] else 0, '00:00', '23:59', hours_json))
        conn.commit()
    return {"success": True}

@app.get("/master-full-services/{master_id}")
def get_master_full_services(master_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, duration_minutes, price, category, description FROM services WHERE is_active = 1")
        all_services = cursor.fetchall()
        cursor.execute("SELECT services FROM masters WHERE id = ?", (master_id,))
        row = cursor.fetchone()
        master_service_ids = json.loads(row['services']) if row and row['services'] else []
        result = []
        for s in all_services:
            if s['id'] in master_service_ids:
                result.append(dict(s))
        return result

@app.post("/master-add-service")
def add_master_service(data: dict):
    master_id = data.get("master_id")
    name = data.get("name")
    duration = data.get("duration_minutes")
    price = data.get("price")
    category = data.get("category", "Основные")
    description = data.get("description", "")
    if not master_id or not name or not duration or not price:
        raise HTTPException(status_code=400, detail="Заполните все поля")
    service_id = str(uuid4())
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO services (id, name, duration_minutes, price, category, description, is_active) VALUES (?, ?, ?, ?, ?, ?, 1)", (service_id, name, duration, price, category, description))
        cursor.execute("SELECT services FROM masters WHERE id = ?", (master_id,))
        row = cursor.fetchone()
        master_services = json.loads(row['services']) if row and row['services'] else []
        master_services.append(service_id)
        cursor.execute("UPDATE masters SET services = ? WHERE id = ?", (json.dumps(master_services), master_id))
        conn.commit()
    return {"success": True, "service_id": service_id}

@app.put("/master-update-service")
def update_master_service(data: dict):
    service_id = data.get("service_id")
    name = data.get("name")
    duration = data.get("duration_minutes")
    price = data.get("price")
    category = data.get("category")
    description = data.get("description")
    if not service_id:
        raise HTTPException(status_code=400, detail="service_id обязателен")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE services SET name = ?, duration_minutes = ?, price = ?, category = ?, description = ? WHERE id = ?", (name, duration, price, category, description, service_id))
        conn.commit()
    return {"success": True}

@app.delete("/master-delete-service/{master_id}/{service_id}")
def delete_master_service(master_id: str, service_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT services FROM masters WHERE id = ?", (master_id,))
        row = cursor.fetchone()
        master_services = json.loads(row['services']) if row and row['services'] else []
        if service_id in master_services:
            master_services.remove(service_id)
        cursor.execute("UPDATE masters SET services = ? WHERE id = ?", (json.dumps(master_services), master_id))
        cursor.execute("SELECT COUNT(*) FROM masters WHERE services LIKE ?", (f'%{service_id}%',))
        count = cursor.fetchone()[0]
        if count == 0:
            cursor.execute("DELETE FROM services WHERE id = ?", (service_id,))
        conn.commit()
    return {"success": True}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

# ========== РЕГИСТРАЦИЯ МАСТЕРА ==========

@app.post("/master-register")
def master_register(data: dict):
    """Регистрация нового мастера"""
    name = data.get("name")
    phone = data.get("phone")
    email = data.get("email")
    password = data.get("password")
    
    if not name or not phone or not email or not password:
        raise HTTPException(status_code=400, detail="Заполните все поля")
    
    if len(password) < 3:
        raise HTTPException(status_code=400, detail="Пароль должен быть не менее 3 символов")
    
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Проверяем, не занят ли телефон
        cursor.execute("SELECT id FROM masters WHERE phone = ?", (phone,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="Телефон уже зарегистрирован")
        
        # Создаём нового мастера
        master_id = str(uuid4())
        password_hash = hash_password(password)
        services_json = json.dumps([])  # Пустой список услуг
        
        cursor.execute("""
            INSERT INTO masters (id, name, phone, email, services, password_hash, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 1)
        """, (master_id, name, phone, email, services_json, password_hash))
        
        # Создаём дефолтное расписание для нового мастера
        for day in range(1, 8):
            is_working = 1 if day <= 5 else 0
            default_hours = json.dumps(['10:00','11:00','12:00','13:00','14:00','15:00','16:00','17:00','18:00','19:00','20:00']) if is_working else json.dumps([])
            cursor.execute("""
                INSERT INTO master_schedule (master_id, day_of_week, is_working, start_time, end_time, hours_json)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (master_id, day, is_working, '10:00', '20:00', default_hours))
        
        conn.commit()
    
    return {"success": True, "message": "Мастер зарегистрирован"}
