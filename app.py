from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit, join_room
from uuid import uuid4
from datetime import datetime, timedelta
from dotenv import load_dotenv
import os
import hashlib
import smtplib
from email.message import EmailMessage

from sqlalchemy import (
    create_engine, Column, Integer, String, ForeignKey, DateTime, UniqueConstraint, text
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

load_dotenv()

# -----------------------
# APP
# -----------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
if not app.config["SECRET_KEY"]:
    raise ValueError("SECRET_KEY non definie dans .env")

APP_PIN = os.getenv("APP_PIN")
if not APP_PIN:
    raise ValueError("APP_PIN non definie dans .env")

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="eventlet",
)

# -----------------------
# HELPERS GENERAUX
# -----------------------
def now_utc():
    return datetime.utcnow()

def norm(s):
    return (s or "").strip()

def clamp_int(x, default=0):
    try:
        return int(x)
    except Exception:
        return default

def iso(dt):
    return (dt.isoformat() + "Z") if dt else ""

def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()

def verify_pin(pin: str, hashed_pin: str) -> bool:
    return hash_pin(pin) == hashed_pin

def today_local_yyyy_mm_dd():
    # Simple: se base sur l'heure serveur. Pour ton usage club, ça suffit.
    return datetime.now().strftime("%Y-%m-%d")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
MAIL_FROM = os.getenv("MAIL_FROM", SMTP_USER)
MAIL_TO = os.getenv("MAIL_TO", "")  # séparé par virgules

def send_email(subject: str, text_body: str, to_list: list[str]):
    if not SMTP_HOST or not SMTP_USER or not SMTP_PASS or not to_list:
        raise RuntimeError("Config email manquante (SMTP_HOST/SMTP_USER/SMTP_PASS/MAIL_TO).")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = MAIL_FROM or SMTP_USER
    msg["To"] = ", ".join(to_list)
    msg.set_content(text_body)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        server.send_message(msg)

def stock_report_text(stock_state: dict) -> str:
    """
    stock_state = { "categories":[...], "items": { "Vodka": {"Grey Goose": 6, ...}, ... } }
    """
    lines = []
    lines.append("RÉCAP STOCK — FIN DE SERVICE")
    lines.append(f"Date/heure (UTC): {now_utc().strftime('%Y-%m-%d %H:%M')}")
    lines.append("")
    cats = stock_state.get("categories") or []
    items = stock_state.get("items") or {}

    if not cats:
        lines.append("Aucune catégorie / stock vide.")
        return "\n".join(lines)

    for cat in cats:
        lines.append(f"=== {cat.upper()} ===")
        cat_items = items.get(cat) or {}
        if not cat_items:
            lines.append("  (vide)")
        else:
            for name in sorted(cat_items.keys(), key=lambda x: x.lower()):
                qty = cat_items.get(name, 0)
                lines.append(f"  - {name} : {qty}")
        lines.append("")

    return "\n".join(lines)


# -----------------------
# DB (SQLite)
# -----------------------
engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///data.db"), echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()

# -----------------------
# MODELES : STOCK
# -----------------------
class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, unique=True)
    items = relationship("StockItem", back_populates="category", cascade="all, delete-orphan")

class StockItem(Base):
    __tablename__ = "stock_items"
    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    name = Column(String, nullable=False)
    qty = Column(Integer, nullable=False, default=0)
    category = relationship("Category", back_populates="items")

    __table_args__ = (UniqueConstraint("category_id", "name", name="uq_category_itemname"),)

# -----------------------
# MODELES : BOUTEILLES (historique)
# -----------------------
class BottleRequest(Base):
    __tablename__ = "bottle_requests"
    id = Column(String, primary_key=True)
    table_name = Column(String, nullable=False)
    person_name = Column(String, nullable=True)
    amount = Column(String, nullable=True)
    music_requested = Column(Integer, nullable=False, default=0)
    music_text = Column(String, nullable=True)
    status = Column(String, nullable=False, default="pending")
    created_at = Column(DateTime, nullable=False, default=now_utc)
    ack_at = Column(DateTime, nullable=True)

# -----------------------
# MODELES : LOGS PIN
# -----------------------
class AccessLog(Base):
    __tablename__ = "access_logs"
    id = Column(Integer, primary_key=True)
    role = Column(String, nullable=False)
    success = Column(Integer, nullable=False)
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc)

def log_access(role: str, success: bool, ip: str = None, user_agent: str = None):
    db = SessionLocal()
    try:
        db.add(AccessLog(
            role=role,
            success=1 if success else 0,
            ip_address=ip,
            user_agent=user_agent,
            created_at=now_utc()
        ))
        db.commit()
    finally:
        db.close()

# -----------------------
# MODELES : SALLE
# -----------------------
class RoomTable(Base):
    __tablename__ = "room_tables"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, unique=True)
    section = Column(String, nullable=False, default="Table Classique")  # Carré VIP / Table Premium / Table Classique
    occupied = Column(Integer, nullable=False, default=0)
    hookah_started_at = Column(DateTime, nullable=True)
    hookah_end_at = Column(DateTime, nullable=True)

# -----------------------
# ✅ MODELES : RESERVATIONS
# -----------------------
class Reservation(Base):
    __tablename__ = "reservations"
    id = Column(String, primary_key=True)  # uuid
    date = Column(String, nullable=False)  # "YYYY-MM-DD" (simple et robuste)
    table_id = Column(Integer, ForeignKey("room_tables.id"), nullable=False)

    client_name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    pax = Column(Integer, nullable=False, default=0)  # nb personnes
    note = Column(String, nullable=True)

    created_at = Column(DateTime, nullable=False, default=now_utc)
    updated_at = Column(DateTime, nullable=False, default=now_utc)

    table = relationship("RoomTable")

    __table_args__ = (
        UniqueConstraint("date", "table_id", name="uq_reservation_date_table"),
    )

Base.metadata.create_all(engine)

def ensure_room_tables_section_column():
    db = SessionLocal()
    try:
        cols = db.execute(text("PRAGMA table_info(room_tables);")).fetchall()
        colnames = [c[1] for c in cols]
        if "section" not in colnames:
            db.execute(text("ALTER TABLE room_tables ADD COLUMN section TEXT NOT NULL DEFAULT 'Table Classique';"))
            db.commit()
    finally:
        db.close()

ensure_room_tables_section_column()

# -----------------------
# SEED DB
# -----------------------
def db_seed_if_empty():
    db = SessionLocal()
    try:
        if db.query(Category).count() == 0:
            vodka = Category(name="Vodka")
            champ = Category(name="Champagne")
            whisky = Category(name="Whisky")
            db.add_all([vodka, champ, whisky])
            db.flush()

            db.add_all([
                StockItem(category_id=vodka.id, name="Grey Goose", qty=6),
                StockItem(category_id=vodka.id, name="Absolut", qty=4),
                StockItem(category_id=champ.id, name="Moët", qty=8),
                StockItem(category_id=whisky.id, name="Jack Daniel's", qty=5),
            ])
            db.commit()
    finally:
        db.close()

def salle_seed_if_empty():
    db = SessionLocal()
    try:
        if db.query(RoomTable).count() == 0:
            db.add_all([
                RoomTable(name="VIP", section="Carré VIP", occupied=0),
                RoomTable(name="ULTRA VIP", section="Carré VIP", occupied=0),
                RoomTable(name="PREMIUM GAUCHE", section="Table Premium", occupied=0),
                RoomTable(name="PREMIUM DROIT", section="Table Premium", occupied=0),
            ])
            db.commit()
    finally:
        db.close()

db_seed_if_empty()
salle_seed_if_empty()

# -----------------------
# HELPERS STOCK
# -----------------------
def get_stock_state():
    db = SessionLocal()
    try:
        cats = db.query(Category).order_by(Category.name.asc()).all()
        categories = [c.name for c in cats]
        items = {}
        for c in cats:
            items[c.name] = {i.name: i.qty for i in sorted(c.items, key=lambda x: x.name.lower())}
        return {"categories": categories, "items": items}
    finally:
        db.close()

def ensure_category(db, cat_name: str):
    cat_name = norm(cat_name)
    if not cat_name:
        return None
    cat = db.query(Category).filter(Category.name == cat_name).one_or_none()
    if not cat:
        cat = Category(name=cat_name)
        db.add(cat)
        db.commit()
        db.refresh(cat)
    return cat

# -----------------------
# HELPERS SALLE
# -----------------------
SECTIONS = ["Carré VIP", "Table Premium", "Table Classique"]

def clamp_section(s: str) -> str:
    s = norm(s)
    return s if s in SECTIONS else "Table Classique"

def get_salle_state():
    db = SessionLocal()
    try:
        tables = db.query(RoomTable).order_by(RoomTable.section.asc(), RoomTable.name.asc()).all()
        out = []
        for t in tables:
            out.append({
                "id": t.id,
                "name": t.name,
                "section": t.section or "Table Classique",
                "occupied": bool(t.occupied),
                "hookah_started_at": iso(t.hookah_started_at),
                "hookah_end_at": iso(t.hookah_end_at),
            })
        return {"tables": out, "sections": SECTIONS}
    finally:
        db.close()

# -----------------------
# ✅ HELPERS RESERVATIONS
# -----------------------
def get_tables_for_reservations():
    db = SessionLocal()
    try:
        tables = db.query(RoomTable).order_by(RoomTable.section.asc(), RoomTable.name.asc()).all()
        return [{
            "id": t.id,
            "name": t.name,
            "section": t.section or "Table Classique",
        } for t in tables]
    finally:
        db.close()

def get_reservations_for_date(date_str: str):
    date_str = norm(date_str)
    if not date_str:
        date_str = today_local_yyyy_mm_dd()

    db = SessionLocal()
    try:
        rows = (
            db.query(Reservation, RoomTable)
            .join(RoomTable, RoomTable.id == Reservation.table_id)
            .filter(Reservation.date == date_str)
            .order_by(RoomTable.section.asc(), RoomTable.name.asc())
            .all()
        )

        out = []
        for r, t in rows:
            out.append({
                "id": r.id,
                "date": r.date,
                "table_id": r.table_id,
                "table_name": t.name,
                "table_section": t.section or "Table Classique",
                "client_name": r.client_name or "",
                "phone": r.phone or "",
                "pax": int(r.pax or 0),
                "note": r.note or "",
                "created_at": iso(r.created_at),
                "updated_at": iso(r.updated_at),
            })
        return out
    finally:
        db.close()

# -----------------------
# ROUTES
# -----------------------
@app.get("/")
def home():
    return render_template("index.html")

@app.get("/bar")
def bar():
    return render_template("bar.html")

@app.get("/dj")
def dj():
    return render_template("dj.html")

@app.get("/stock")
def stock():
    return render_template("stock.html")

@app.get("/admin")
def admin():
    return render_template("admin.html")

@app.get("/salle")
def salle():
    return render_template("salle.html")

# ✅ NEW
@app.get("/reservations")
def reservations():
    return render_template("reservations.html")

@app.get("/ping")
def ping():
    return "OK PING"

@app.post("/check-pin")
def check_pin():
    data = request.get_json(force=True, silent=True) or {}
    pin = str(data.get("pin", "")).strip()
    role = str(data.get("role", "bar")).strip()

    ip = request.remote_addr
    user_agent = request.headers.get("User-Agent", "")

    pin_hash = hash_pin(APP_PIN)
    if verify_pin(pin, pin_hash):
        log_access(role, success=True, ip=ip, user_agent=user_agent)
        return jsonify({"ok": True})

    log_access(role, success=False, ip=ip, user_agent=user_agent)
    return jsonify({"ok": False}), 401

# -----------------------
# SOCKET : ROLES
# -----------------------
@socketio.on("join_role")
def join_role(data):
    role = (data or {}).get("role", "bar")
    allowed = ("bar", "dj", "salle", "stock", "admin", "reservations")
    if role not in allowed:
        role = "bar"
    join_room(role)

# -----------------------
# SOCKET : ENVOI BOUTEILLE
# -----------------------
@socketio.on("bar_send_request")
def bar_send_request(data):
    data = data or {}
    table = norm(data.get("table"))
    if not table:
        return

    req_id = str(uuid4())

    db = SessionLocal()
    try:
        req = BottleRequest(
            id=req_id,
            table_name=table,
            person_name=norm(data.get("name")) or None,
            amount=norm(data.get("amount")) or None,
            music_requested=1 if bool(data.get("music_requested")) else 0,
            music_text=norm(data.get("music_text")) or None,
            status="pending",
            created_at=now_utc(),
        )
        db.add(req)
        db.commit()
    finally:
        db.close()

    payload = {
        "id": req_id,
        "table": table,
        "name": norm(data.get("name")),
        "amount": norm(data.get("amount")),
        "music_requested": bool(data.get("music_requested")),
        "music_text": norm(data.get("music_text")),
        "status": "pending",
        "created_at": now_utc().isoformat() + "Z",
    }

    emit("dj_new_request", payload, room="dj")

@socketio.on("dj_ack_request")
def dj_ack_request(data):
    data = data or {}
    req_id = data.get("id")
    if not req_id:
        return

    table_name = None

    db = SessionLocal()
    try:
        req = db.query(BottleRequest).filter(BottleRequest.id == req_id).one_or_none()
        if not req:
            return

        req.status = "acknowledged"
        req.ack_at = now_utc()
        table_name = req.table_name
        db.commit()
    finally:
        db.close()

    emit("bar_request_ack", {"id": req_id, "table": table_name}, room="bar")

# -----------------------
# SOCKET : HISTORIQUE DJ
# -----------------------
@socketio.on("history_get")
def history_get(data):
    data = data or {}
    limit = data.get("limit", 200)

    try:
        limit = int(limit)
    except Exception:
        limit = 200

    limit = max(1, min(limit, 1000))

    payload = []
    db = SessionLocal()
    try:
        rows = (
            db.query(BottleRequest)
            .order_by(BottleRequest.created_at.desc())
            .limit(limit)
            .all()
        )
        for r in rows:
            payload.append({
                "id": r.id,
                "table": r.table_name,
                "name": r.person_name or "",
                "amount": r.amount or "",
                "created_at": iso(r.created_at),
            })
    finally:
        db.close()

    emit("history_state", {"items": payload})

@socketio.on("history_clear")
def history_clear():
    db = SessionLocal()
    try:
        db.query(BottleRequest).delete()
        db.commit()
    finally:
        db.close()

    emit("history_state", {"items": []})

# -----------------------
# SOCKET : STOCK
# -----------------------
@socketio.on("stock_get")
def stock_get():
    emit("stock_state", get_stock_state())

@socketio.on("stock_add_category")
def stock_add_category(data):
    data = data or {}
    cat_name = norm(data.get("category"))
    if not cat_name:
        return

    db = SessionLocal()
    try:
        ensure_category(db, cat_name)
    finally:
        db.close()

    emit("stock_state", get_stock_state(), room="bar")

@socketio.on("stock_delete_category")
def stock_delete_category(data):
    data = data or {}
    cat_name = norm(data.get("category"))
    if not cat_name:
        return

    db = SessionLocal()
    try:
        cat = db.query(Category).filter(Category.name == cat_name).one_or_none()
        if cat:
            db.delete(cat)
            db.commit()
    finally:
        db.close()

    emit("stock_state", get_stock_state(), room="bar")

@socketio.on("stock_set_item")
def stock_set_item(data):
    data = data or {}
    cat_name = norm(data.get("category"))
    item_name = norm(data.get("name"))
    qty = max(clamp_int(data.get("qty"), 0), 0)
    if not cat_name or not item_name:
        return

    db = SessionLocal()
    try:
        cat = ensure_category(db, cat_name)
        if not cat:
            return

        item = (
            db.query(StockItem)
            .filter(StockItem.category_id == cat.id, StockItem.name == item_name)
            .one_or_none()
        )
        if not item:
            item = StockItem(category_id=cat.id, name=item_name, qty=qty)
            db.add(item)
        else:
            item.qty = qty
        db.commit()
    finally:
        db.close()

    emit("stock_state", get_stock_state(), room="bar")

@socketio.on("stock_adjust_item")
def stock_adjust_item(data):
    data = data or {}
    cat_name = norm(data.get("category"))
    item_name = norm(data.get("name"))
    delta = clamp_int(data.get("delta"), 0)
    if not cat_name or not item_name:
        return

    db = SessionLocal()
    try:
        cat = db.query(Category).filter(Category.name == cat_name).one_or_none()
        if not cat:
            return

        item = (
            db.query(StockItem)
            .filter(StockItem.category_id == cat.id, StockItem.name == item_name)
            .one_or_none()
        )
        if not item:
            item = StockItem(category_id=cat.id, name=item_name, qty=max(delta, 0))
            db.add(item)
        else:
            item.qty = max(int(item.qty or 0) + delta, 0)
        db.commit()
    finally:
        db.close()

    emit("stock_state", get_stock_state(), room="bar")

@socketio.on("stock_delete_item")
def stock_delete_item(data):
    data = data or {}
    cat_name = norm(data.get("category"))
    item_name = norm(data.get("name"))
    if not cat_name or not item_name:
        return

    db = SessionLocal()
    try:
        cat = db.query(Category).filter(Category.name == cat_name).one_or_none()
        if not cat:
            return

        item = (
            db.query(StockItem)
            .filter(StockItem.category_id == cat.id, StockItem.name == item_name)
            .one_or_none()
        )
        if item:
            db.delete(item)
            db.commit()
    finally:
        db.close()

    emit("stock_state", get_stock_state(), room="bar")

@socketio.on("stock_end_service_email")
def stock_end_service_email(data):
    data = data or {}

    # Destinataire(s) : priorité à ce que le front envoie, sinon MAIL_TO
    to_raw = norm(data.get("to")) or MAIL_TO
    to_list = [x.strip() for x in (to_raw or "").split(",") if x.strip()]

    try:
        state = get_stock_state()
        body = stock_report_text(state)
        subject = f"Stock — Fin de service ({datetime.now().strftime('%d/%m/%Y')})"

        send_email(subject, body, to_list)

        emit("stock_end_service_result", {
            "ok": True,
            "message": f"Email envoyé à: {', '.join(to_list)}"
        })
    except Exception as e:
        emit("stock_end_service_result", {
            "ok": False,
            "message": f"Erreur envoi email: {str(e)}"
        })


# -----------------------
# SOCKET : SALLE
# -----------------------
@socketio.on("salle_get")
def salle_get():
    emit("salle_state", get_salle_state())

@socketio.on("salle_add_table")
def salle_add_table(data):
    data = data or {}
    name = norm(data.get("name"))
    section = clamp_section(data.get("section"))
    if not name:
        return

    db = SessionLocal()
    try:
        exists = db.query(RoomTable).filter(RoomTable.name == name).one_or_none()
        if not exists:
            db.add(RoomTable(name=name, section=section, occupied=0))
            db.commit()
    finally:
        db.close()

    emit("salle_state", get_salle_state(), room="salle")

@socketio.on("salle_delete_table")
def salle_delete_table(data):
    data = data or {}
    table_id = clamp_int(data.get("id"), 0)
    if not table_id:
        return

    db = SessionLocal()
    try:
        t = db.query(RoomTable).filter(RoomTable.id == table_id).one_or_none()
        if t:
            db.delete(t)
            db.commit()
    finally:
        db.close()

    emit("salle_state", get_salle_state(), room="salle")

@socketio.on("salle_set_occupied")
def salle_set_occupied(data):
    data = data or {}
    table_id = clamp_int(data.get("id"), 0)
    occ = data.get("occupied", None)
    if not table_id:
        return

    db = SessionLocal()
    try:
        t = db.query(RoomTable).filter(RoomTable.id == table_id).one_or_none()
        if not t:
            return

        if occ is None:
            t.occupied = 0 if t.occupied else 1
        else:
            t.occupied = 1 if bool(occ) else 0

        if not t.occupied:
            t.hookah_started_at = None
            t.hookah_end_at = None

        db.commit()
    finally:
        db.close()

    emit("salle_state", get_salle_state(), room="salle")

@socketio.on("salle_set_section")
def salle_set_section(data):
    data = data or {}
    table_id = clamp_int(data.get("id"), 0)
    section = clamp_section(data.get("section"))
    if not table_id:
        return

    db = SessionLocal()
    try:
        t = db.query(RoomTable).filter(RoomTable.id == table_id).one_or_none()
        if not t:
            return
        t.section = section
        db.commit()
    finally:
        db.close()

    emit("salle_state", get_salle_state(), room="salle")

@socketio.on("salle_hookah_start")
def salle_hookah_start(data):
    data = data or {}
    table_id = clamp_int(data.get("id"), 0)
    minutes = clamp_int(data.get("minutes"), 60)
    minutes = max(1, min(minutes, 360))
    if not table_id:
        return

    db = SessionLocal()
    try:
        t = db.query(RoomTable).filter(RoomTable.id == table_id).one_or_none()
        if not t:
            return

        t.occupied = 1
        t.hookah_started_at = now_utc()
        t.hookah_end_at = now_utc() + timedelta(minutes=minutes)
        db.commit()
    finally:
        db.close()

    emit("salle_state", get_salle_state(), room="salle")

@socketio.on("salle_hookah_stop")
def salle_hookah_stop(data):
    data = data or {}
    table_id = clamp_int(data.get("id"), 0)
    if not table_id:
        return

    db = SessionLocal()
    try:
        t = db.query(RoomTable).filter(RoomTable.id == table_id).one_or_none()
        if not t:
            return

        t.hookah_started_at = None
        t.hookah_end_at = None
        db.commit()
    finally:
        db.close()

    emit("salle_state", get_salle_state(), room="salle")

# -----------------------
# ✅ SOCKET : RESERVATIONS
# -----------------------
@socketio.on("reservations_get_tables")
def reservations_get_tables():
    emit("reservations_tables_state", {"tables": get_tables_for_reservations(), "sections": SECTIONS})

@socketio.on("reservations_get_for_date")
def reservations_get_for_date(data):
    data = data or {}
    date_str = norm(data.get("date")) or today_local_yyyy_mm_dd()
    items = get_reservations_for_date(date_str)
    emit("reservations_state", {"date": date_str, "items": items})

@socketio.on("reservations_add")
def reservations_add(data):
    data = data or {}
    date_str = norm(data.get("date"))
    table_id = clamp_int(data.get("table_id"), 0)

    if not date_str or not table_id:
        return

    client_name = norm(data.get("client_name")) or None
    phone = norm(data.get("phone")) or None
    pax = clamp_int(data.get("pax"), 0)
    note = norm(data.get("note")) or None

    db = SessionLocal()
    try:
        # Vérifie table existante
        t = db.query(RoomTable).filter(RoomTable.id == table_id).one_or_none()
        if not t:
            return

        # Upsert (1 réservation par table + date)
        existing = (
            db.query(Reservation)
            .filter(Reservation.date == date_str, Reservation.table_id == table_id)
            .one_or_none()
        )

        if not existing:
            r = Reservation(
                id=str(uuid4()),
                date=date_str,
                table_id=table_id,
                client_name=client_name,
                phone=phone,
                pax=max(pax, 0),
                note=note,
                created_at=now_utc(),
                updated_at=now_utc(),
            )
            db.add(r)
        else:
            existing.client_name = client_name
            existing.phone = phone
            existing.pax = max(pax, 0)
            existing.note = note
            existing.updated_at = now_utc()

        db.commit()
    finally:
        db.close()

    emit("reservations_state", {"date": date_str, "items": get_reservations_for_date(date_str)}, room="reservations")

@socketio.on("reservations_delete")
def reservations_delete(data):
    data = data or {}
    res_id = norm(data.get("id"))
    date_str = norm(data.get("date"))  # pour refresh

    if not res_id:
        return

    db = SessionLocal()
    try:
        r = db.query(Reservation).filter(Reservation.id == res_id).one_or_none()
        if r:
            date_str = date_str or r.date
            db.delete(r)
            db.commit()
    finally:
        db.close()

    if not date_str:
        date_str = today_local_yyyy_mm_dd()

    emit("reservations_state", {"date": date_str, "items": get_reservations_for_date(date_str)}, room="reservations")

# -----------------------
# SOCKET : ADMIN
# -----------------------
@socketio.on("admin_get_access_logs")
def admin_get_access_logs(data):
    data = data or {}
    limit = data.get("limit", 100)
    try:
        limit = int(limit)
    except Exception:
        limit = 100
    limit = max(1, min(limit, 500))

    payload = []
    db = SessionLocal()
    try:
        logs = (
            db.query(AccessLog)
            .order_by(AccessLog.created_at.desc())
            .limit(limit)
            .all()
        )
        for log in logs:
            payload.append({
                "id": log.id,
                "role": log.role,
                "success": bool(log.success),
                "ip_address": log.ip_address or "—",
                "user_agent": log.user_agent or "—",
                "created_at": iso(log.created_at),
            })
    finally:
        db.close()

    emit("admin_access_logs_state", {"logs": payload})

@socketio.on("admin_clear_access_logs")
def admin_clear_access_logs():
    db = SessionLocal()
    try:
        db.query(AccessLog).delete()
        db.commit()
    finally:
        db.close()

    emit("admin_access_logs_state", {"logs": []})

# -----------------------
if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "5050"))
    debug = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    socketio.run(app, host=host, port=port, debug=debug, use_reloader=False)
