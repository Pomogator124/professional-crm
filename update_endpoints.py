# Добавьте эти эндпоинты в main.py

# Таблица для хранения расписания мастеров
cursor.execute('''
    CREATE TABLE IF NOT EXISTS master_schedule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        master_id TEXT NOT NULL,
        day_of_week INTEGER NOT NULL,
        is_working INTEGER DEFAULT 1,
        start_time TEXT DEFAULT '10:00',
        end_time TEXT DEFAULT '20:00',
        FOREIGN KEY (master_id) REFERENCES masters(id),
        UNIQUE(master_id, day_of_week)
    )
''')

# Эндпоинты для расписания
@app.get("/master-schedule/{master_id}")
def get_master_schedule(master_id: str):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT day_of_week, is_working, start_time, end_time FROM master_schedule WHERE master_id = ?", (master_id,))
        rows = cursor.fetchall()
        return [{"day_of_week": row['day_of_week'], "is_working": bool(row['is_working']), "start": row['start_time'], "end": row['end_time']} for row in rows]

@app.post("/master-schedule")
def save_master_schedule(data: dict):
    master_id = data.get("master_id")
    schedule = data.get("schedule", [])
    with get_db() as conn:
        cursor = conn.cursor()
        for item in schedule:
            cursor.execute("""
                INSERT OR REPLACE INTO master_schedule (master_id, day_of_week, is_working, start_time, end_time)
                VALUES (?, ?, ?, ?, ?)
            """, (master_id, item['day_of_week'], 1 if item['is_working'] else 0, item['start'], item['end']))
        conn.commit()
    return {"success": True}

# Обновленный эндпоинт расписания с учетом личных настроек мастера
@app.get("/masters/{master_id}/schedule")
def get_master_schedule_v2(master_id: str, date: str, day: int = None):
    with get_db() as conn:
        cursor = conn.cursor()
        # Получаем личное расписание мастера
        cursor.execute("SELECT is_working, start_time, end_time FROM master_schedule WHERE master_id = ? AND day_of_week = ?", (master_id, day))
        custom = cursor.fetchone()
        
        if custom and not custom['is_working']:
            return {"is_day_off": True, "slots": []}
        
        work_start = custom['start_time'] if custom else "10:00"
        work_end = custom['end_time'] if custom else "20:00"
        
        start_dt = datetime.strptime(f"{date} {work_start}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{date} {work_end}", "%Y-%m-%d %H:%M")
        
        cursor.execute("SELECT datetime_start, datetime_end FROM bookings WHERE master_id = ? AND date(datetime_start) = ? AND status IN ('pending', 'confirmed')", (master_id, date))
        bookings = cursor.fetchall()
        
        slots = []
        current = start_dt
        while current < end_dt:
            is_busy = False
            slot_end = current + timedelta(minutes=30)
            for b in bookings:
                b_start = datetime.fromisoformat(b['datetime_start'])
                b_end = datetime.fromisoformat(b['datetime_end'])
                if not (slot_end <= b_start or current >= b_end):
                    is_busy = True
                    break
            slots.append({"time": current.strftime("%H:%M"), "available": not is_busy})
            current += timedelta(minutes=30)
        
        return {"is_day_off": False, "slots": slots}
