from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict
from datetime import datetime, timedelta, date
from uuid import uuid4
import sqlite3
import json
import hashlib
import secrets
from contextlib import contextmanager

app = FastAPI(title="Masters CRM Professional", version="2.0.0")

# Безопасность
security = HTTPBasic()

# Настройки CORS для продакшена
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8080", "http://127.0.0.1:8080"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Расширенные модели данных ---
class Service(BaseModel):
    id: str
    name: str
    duration_minutes: int
    price: int
    category: str = "Основные"
    description: Optional[str] = None

class Master(BaseModel):
    id: str
    name: str
    phone: str
    email: Optional[str] = None
    services: List[str]
    work_start: str = "10:00"
    work_end: str = "20:00"
    break_start: Optional[str] = "14:00"
    break_end: Optional[str] = "15:00"
    is_active: bool = True
    password_hash: str = ""

class Client(BaseModel):
    id: str
    name: str
    phone: str
    email: Optional[str] = None
    birthday: Optional[str] = None
    total_visits: int = 0
    total_spent: int = 0
    bonus_points: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())

class BookingCreate(BaseModel):
    master_id: str
    service_id: str
    client_name: str
    client_phone: str
    client_email: Optional[str] = None
    datetime_start: str
    comment: Optional[str] = None

class Booking(BaseModel):
    id: str
    master_id: str
    service_id: str
    client_id: str
    datetime_start: str
    datetime_end: str
    status: str  # pending, confirmed, completed, cancelled, no_show
    price: int
    comment: Optional[str] = None
    created_at: str

class Review(BaseModel):
    id: str
    booking_id: str
    client_name: str
    rating: int  # 1-5
    comment: str
    created_at: str

# --- Управление базой данных ---
@contextmanager
def get_db():
    conn = sqlite3.connect('data/masters.db')
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_database():
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Таблица мастеров (с паролями)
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
        
        # Таблица клиентов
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
        
        # Таблица услуг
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
        
        # Таблица бронирований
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
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (master_id) REFERENCES masters(id),
                FOREIGN KEY (service_id) REFERENCES services(id),
                FOREIGN KEY (client_id) REFERENCES clients(id)
            )
        ''')
        
        # Таблица отзывов
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS reviews (
                id TEXT PRIMARY KEY,
                booking_id TEXT UNIQUE NOT NULL,
                client_name TEXT NOT NULL,
                rating INTEGER NOT NULL,
                comment TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (booking_id) REFERENCES bookings(id)
            )
        ''')
        
        # Индексы для быстрого поиска
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bookings_master_date ON bookings(master_id, datetime_start)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bookings_client ON bookings(client_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_bookings_status ON bookings(status)')
        
        # Добавляем демо-данные, если база пуста
        cursor.execute("SELECT COUNT(*) FROM services")
        if cursor.fetchone()[0] == 0:
            # Услуги
            demo_services = [
                ('s1', 'Маникюр классический', 60, 1500, 'Ногтевой сервис', 'Классический маникюр с покрытием'),
                ('s2', 'Педикюр', 90, 2500, 'Ногтевой сервис', 'Полный педикюр с покрытием'),
                ('s3', 'Покрытие гель-лак', 45, 1200, 'Ногтевой сервис', 'Снятие и покрытие гель-лаком'),
                ('s4', 'Наращивание ногтей', 120, 3500, 'Ногтевой сервис', 'Наращивание гелем'),
                ('s5', 'Окрашивание бровей', 30, 800, 'Брови', 'Окрашивание хной или краской'),
                ('s6', 'Коррекция бровей', 30, 700, 'Брови', 'Ваксинг или нитью'),
                ('s7', 'Массаж лица', 60, 2000, 'Уход', 'Классический массаж лица'),
                ('s8', 'Чистка лица', 90, 3000, 'Уход', 'Ультразвуковая чистка'),
            ]
            cursor.executemany("INSERT INTO services (id, name, duration_minutes, price, category, description) VALUES (?, ?, ?, ?, ?, ?)", demo_services)
            
            # Мастера (пароль: master123)
            demo_masters = [
                ('m1', 'Анна Смирнова', '+79001234567', 'anna@masters.ru', json.dumps(['s1','s2','s3','s4']), hashlib.sha256('master123'.encode()).hexdigest()),
                ('m2', 'Елена Козлова', '+79007654321', 'elena@masters.ru', json.dumps(['s1','s3','s5','s6']), hashlib.sha256('master123'.encode()).hexdigest()),
                ('m3', 'Мария Иванова', '+79009998877', 'maria@masters.ru', json.dumps(['s7','s8']), hashlib.sha256('master123'.encode()).hexdigest()),
            ]
            for m in demo_masters:
                cursor.execute("INSERT INTO masters (id, name, phone, email, services, password_hash) VALUES (?, ?, ?, ?, ?, ?)", m)
        
        conn.commit()

# Инициализируем БД
init_database()

# --- Вспомогательные функции ---
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, hash: str) -> bool:
    return hash_password(password) == hash

def get_service(service_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM services WHERE id = ? AND is_active = 1", (service_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_or_create_client(name: str, phone: str, email: str = None) -> str:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM clients WHERE phone = ?", (phone,))
        row = cursor.fetchone()
        
        if row:
            return row['id']
        else:
            client_id = str(uuid4())
            cursor.execute("""
                INSERT INTO clients (id, name, phone, email)
                VALUES (?, ?, ?, ?)
            """, (client_id, name, phone, email))
            return client_id

def authenticate_master(phone: str, password: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM masters WHERE phone = ? AND is_active = 1", (phone,))
        master = cursor.fetchone()
        
        if master and verify_password(password, master['password_hash']):
            return dict(master)
        return None

# --- API Эндпоинты ---
@app.get("/")
def read_root():
    return {
        "app": "Masters CRM Professional",
        "version": "2.0.0",
        "status": "online",
        "endpoints": ["/services", "/masters", "/bookings", "/analytics"]
    }

@app.post("/auth/login")
def login(credentials: HTTPBasicCredentials = Depends(security)):
    master = authenticate_master(credentials.username, credentials.password)
    if not master:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный телефон или пароль",
            headers={"WWW-Authenticate": "Basic"},
        )
    return {
        "success": True,
        "master": {
            "id": master['id'],
            "name": master['name'],
            "phone": master['phone'],
            "email": master['email']
        },
        "token": secrets.token_urlsafe(32)  # В реальном проекте используйте JWT
    }

@app.get("/services")
def get_services():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, duration_minutes, price, category, description FROM services WHERE is_active = 1")
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

@app.get("/masters")
def get_masters():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, name, phone, email, services, work_start, work_end, is_active 
            FROM masters WHERE is_active = 1
        """)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

@app.get("/masters/{master_id}/schedule")
def get_master_schedule(master_id: str, date: str):
    """Получить расписание мастера на конкретный день с визуализацией"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Получаем настройки мастера
        cursor.execute("SELECT work_start, work_end, break_start, break_end FROM masters WHERE id = ?", (master_id,))
        master = cursor.fetchone()
        if not master:
            raise HTTPException(status_code=404, detail="Мастер не найден")
        
        work_start = datetime.strptime(f"{date} {master['work_start']}", "%Y-%m-%d %H:%M")
        work_end = datetime.strptime(f"{date} {master['work_end']}", "%Y-%m-%d %H:%M")
        
        # Получаем все записи на этот день
        cursor.execute("""
            SELECT datetime_start, datetime_end, status, service_id
            FROM bookings 
            WHERE master_id = ? AND date(datetime_start) = ? AND status IN ('pending', 'confirmed')
        """, (master_id, date))
        bookings = cursor.fetchall()
        
        # Генерируем слоты по 30 минут
        slots = []
        current = work_start
        while current < work_end:
            slot_end = current + timedelta(minutes=30)
            
            # Проверка перерыва
            is_break = False
            if master['break_start'] and master['break_end']:
                break_start = datetime.strptime(f"{date} {master['break_start']}", "%Y-%m-%d %H:%M")
                break_end = datetime.strptime(f"{date} {master['break_end']}", "%Y-%m-%d %H:%M")
                if break_start <= current < break_end:
                    is_break = True
            
            # Проверка занятости
            is_busy = False
            booking_info = None
            for booking in bookings:
                booking_start = datetime.fromisoformat(booking['datetime_start'])
                booking_end = datetime.fromisoformat(booking['datetime_end'])
                if not (slot_end <= booking_start or current >= booking_end):
                    is_busy = True
                    booking_info = {"status": booking['status'], "service_id": booking['service_id']}
                    break
            
            slots.append({
                "time": current.strftime("%H:%M"),
                "available": not (is_busy or is_break),
                "is_break": is_break,
                "booking": booking_info
            })
            current += timedelta(minutes=30)
        
        return {"master_id": master_id, "date": date, "slots": slots}

@app.post("/bookings")
def create_booking(booking_data: BookingCreate):
    # Получаем услугу
    service = get_service(booking_data.service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Услуга не найдена")
    
    # Получаем или создаём клиента
    client_id = get_or_create_client(
        booking_data.client_name,
        booking_data.client_phone,
        booking_data.client_email
    )
    
    # Вычисляем время окончания
    start_time = datetime.fromisoformat(booking_data.datetime_start)
    end_time = start_time + timedelta(minutes=service['duration_minutes'])
    
    # Проверяем пересечения
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id FROM bookings 
            WHERE master_id = ? AND status IN ('pending', 'confirmed')
            AND datetime_start < ? AND datetime_end > ?
        """, (booking_data.master_id, end_time.isoformat(), start_time.isoformat()))
        
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Это время уже занято")
        
        # Создаём бронирование
        booking_id = str(uuid4())
        cursor.execute("""
            INSERT INTO bookings (id, master_id, service_id, client_id, datetime_start, datetime_end, price, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (booking_id, booking_data.master_id, booking_data.service_id, client_id,
              booking_data.datetime_start, end_time.isoformat(), service['price'], booking_data.comment))
        
        # Обновляем статистику клиента
        cursor.execute("""
            UPDATE clients 
            SET total_visits = total_visits + 1, total_spent = total_spent + ?
            WHERE id = ?
        """, (service['price'], client_id))
        
        conn.commit()
    
    return {
        "success": True,
        "booking_id": booking_id,
        "message": f"Вы успешно записаны! Услуга: {service['name']}, {start_time.strftime('%d.%m.%Y %H:%M')}"
    }

@app.get("/analytics/master/{master_id}")
def get_master_analytics(master_id: str, period: str = "month"):
    """Аналитика для мастера: доход, количество записей, популярные услуги"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Общая статистика
        cursor.execute("""
            SELECT 
                COUNT(*) as total_bookings,
                SUM(price) as total_revenue,
                AVG(price) as avg_check,
                COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed
            FROM bookings 
            WHERE master_id = ? AND status != 'cancelled'
        """, (master_id,))
        stats = cursor.fetchone()
        
        # Популярные услуги
        cursor.execute("""
            SELECT s.name, COUNT(*) as count, SUM(b.price) as revenue
            FROM bookings b
            JOIN services s ON b.service_id = s.id
            WHERE b.master_id = ? AND b.status = 'completed'
            GROUP BY b.service_id
            ORDER BY count DESC
            LIMIT 5
        """, (master_id,))
        popular_services = [dict(row) for row in cursor.fetchall()]
        
        # Загрузка по дням (последние 30 дней)
        cursor.execute("""
            SELECT date(datetime_start) as day, COUNT(*) as count, SUM(price) as revenue
            FROM bookings
            WHERE master_id = ? AND datetime_start >= date('now', '-30 days')
            GROUP BY date(datetime_start)
            ORDER BY day
        """, (master_id,))
        daily_stats = [dict(row) for row in cursor.fetchall()]
        
        return {
            "total_bookings": stats['total_bookings'] or 0,
            "total_revenue": stats['total_revenue'] or 0,
            "avg_check": round(stats['avg_check'] or 0, 2),
            "completion_rate": round((stats['completed'] or 0) / (stats['total_bookings'] or 1) * 100, 1),
            "popular_services": popular_services,
            "daily_stats": daily_stats
        }

@app.post("/reviews")
def add_review(review: Review):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO reviews (id, booking_id, client_name, rating, comment)
            VALUES (?, ?, ?, ?, ?)
        """, (review.id, review.booking_id, review.client_name, review.rating, review.comment))
        conn.commit()
    return {"success": True, "message": "Спасибо за отзыв!"}

@app.get("/reviews/{master_id}")
def get_master_reviews(master_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT r.rating, r.comment, r.created_at, r.client_name
            FROM reviews r
            JOIN bookings b ON r.booking_id = b.id
            WHERE b.master_id = ?
            ORDER BY r.created_at DESC
            LIMIT 20
        """, (master_id,))
        return [dict(row) for row in cursor.fetchall()]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
