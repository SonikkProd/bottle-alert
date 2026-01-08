from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room
from uuid import uuid4
from datetime import datetime
from flask import jsonify

from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, DateTime, UniqueConstraint
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

# -----------------------
# APP
# -----------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = "change-me"

APP_PIN = "1234"  # 🔐 change-le


socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="eventlet",
)

def now_utc():
    return datetime.utcnow()

def norm(s):
    return (s or "").strip()

def clamp_int(x, default=0):
    try:
        return int(x)
    except Exception:
        return default

# -----------------------
# DB (SQLite)
# -----------------------
engine = create_engine("sqlite:///data.db", echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()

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

    __table_args__ = (
        UniqueConstraint("category_id", "name", name="uq_category_itemname"),
    )

# Optionnel : historique des demandes Bar→DJ
class BottleRequest(Base):
    __tablename__ = "bottle_requests"
    id = Column(String, primary_key=True)  # uuid
    table_name = Column(String, nullable=False)
    person_name = Column(String, nullable=True)
    amount = Column(String, nullable=True)
    music_requested = Column(Integer, nullable=False, default=0)  # 0/1
    music_text = Column(String, nullable=True)
    status = Column(String, nullable=False, default="pending")  # pending/acknowledged
    created_at = Column(DateTime, nullable=False, default=now_utc)
    ack_at = Column(DateTime, nullable=True)

Base.metadata.create_all(engine)

def db_seed_if_empty():
    """Crée quelques catégories/items de base si DB vide."""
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

db_seed_if_empty()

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

@app.get("/ping")
def ping():
    return "OK PING"

@app.post("/check-pin")
def check_pin():
    data = request.get_json(force=True, silent=True) or {}
    pin = str(data.get("pin", "")).strip()

    if pin == APP_PIN:
        return jsonify({"ok": True})
    return jsonify({"ok": False}), 401

# -----------------------
# SOCKET : ROLES
# -----------------------
@socketio.on("join_role")
def join_role(data):
    role = (data or {}).get("role", "bar")
    if role not in ("bar", "dj"):
        role = "bar"
    join_room(role)



# -----------------------
# SOCKET : ENVOI BOUTEILLE (persisté)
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
        table_name = req.table_name  # ✅ on copie avant fermeture session

        db.commit()
    finally:
        db.close()

    # ✅ maintenant on émet avec une valeur simple (safe)
    emit("bar_request_ack", {"id": req_id, "table": table_name}, room="bar")

@socketio.on("history_get")
def history_get(data):
    data = data or {}
    limit = data.get("limit", 200)

    try:
        limit = int(limit)
    except Exception:
        limit = 200

    limit = max(1, min(limit, 1000))

    payload = []  # ✅ toujours défini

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
                "created_at": (r.created_at.isoformat() + "Z") if r.created_at else "",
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
# SOCKET : STOCK (persisté)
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
    qty = clamp_int(data.get("qty"), 0)
    qty = max(qty, 0)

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

# -----------------------
if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000, debug=True)
