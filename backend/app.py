import json
import os
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

import bcrypt
import redis
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required
from sqlalchemy import Column, DateTime, Integer, Numeric, String, create_engine, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+psycopg2://{os.getenv('POSTGRES_USER', 'postgres')}:{os.getenv('POSTGRES_PASSWORD', 'postgres')}@postgres:5432/{os.getenv('POSTGRES_DB', 'products_db')}",
)
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-me")
QUEUE_KEY = "products_queue"

Base = declarative_base()


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    nome = Column(String, nullable=False)
    marca = Column(String, nullable=False)
    valor = Column(Numeric(10, 2), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)


class NoopRedisClient:
    def rpush(self, *_args: Any, **_kwargs: Any) -> None:
        return


def create_db_engine_with_retry(max_attempts: int = 30):
    for attempt in range(1, max_attempts + 1):
        try:
            engine = create_engine(DATABASE_URL, pool_pre_ping=True)
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return engine
        except Exception as exc:
            print(f"db connection failed attempt={attempt} msg={exc}", flush=True)
            time.sleep(2)
    raise RuntimeError("database unavailable")


def create_redis_client_with_retry(max_attempts: int = 30):
    for attempt in range(1, max_attempts + 1):
        try:
            client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
            client.ping()
            return client
        except Exception as exc:
            print(f"redis connection failed attempt={attempt} msg={exc}", flush=True)
            time.sleep(2)
    raise RuntimeError("redis unavailable")


engine = None
SessionLocal = None
redis_client = None


# Seed obrigatório para garantir usuário admin disponível no startup.
def seed_admin_user() -> None:
    with SessionLocal() as session:
        user = session.query(User).filter(User.username == "admin").first()
        if user is None:
            password_hash = bcrypt.hashpw("admin123".encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            session.add(User(username="admin", password_hash=password_hash))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()


def initialize_runtime() -> None:
    global engine
    global SessionLocal
    global redis_client

    if os.getenv("TESTING") == "1":
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        redis_client = NoopRedisClient()
    else:
        engine = create_db_engine_with_retry()
        SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
        redis_client = create_redis_client_with_retry()

    Base.metadata.create_all(bind=engine)
    seed_admin_user()


initialize_runtime()

app = Flask(__name__)
app.config["JWT_SECRET_KEY"] = JWT_SECRET_KEY
jwt = JWTManager(app)
CORS(app, resources={r"/*": {"origins": ["http://localhost:4200", "http://127.0.0.1:4200"]}})


def serialize_product(product: Product) -> dict:
    return {
        "id": product.id,
        "nome": product.nome,
        "marca": product.marca,
        "valor": float(product.valor),
        "created_at": product.created_at.isoformat() if product.created_at else None,
        "updated_at": product.updated_at.isoformat() if product.updated_at else None,
    }


def validate_product_payload(payload: dict):
    if not isinstance(payload, dict):
        return None, "JSON inválido"

    nome = str(payload.get("nome", "")).strip()
    marca = str(payload.get("marca", "")).strip()

    if not nome:
        return None, "nome é obrigatório"
    if not marca:
        return None, "marca é obrigatória"

    try:
        valor = Decimal(str(payload.get("valor")))
    except (InvalidOperation, TypeError, ValueError):
        return None, "valor deve ser numérico"

    if valor < 0:
        return None, "valor deve ser >= 0"

    return {"nome": nome, "marca": marca, "valor": valor.quantize(Decimal("0.01"))}, None


def enqueue(op: str, data: dict) -> None:
    message = {
        "op": op,
        "data": data,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    redis_client.rpush(QUEUE_KEY, json.dumps(message))


@app.post("/auth/login")
def login():
    payload = request.get_json(silent=True) or {}
    username = str(payload.get("username", ""))
    password = str(payload.get("password", ""))

    with SessionLocal() as session:
        user = session.query(User).filter(User.username == username).first()

    if user is None or not bcrypt.checkpw(password.encode("utf-8"), user.password_hash.encode("utf-8")):
        return jsonify({"error": "credenciais inválidas"}), 401

    access_token = create_access_token(identity=user.username)
    return jsonify({"access_token": access_token}), 200


@app.get("/products")
@jwt_required()
def list_products():
    with SessionLocal() as session:
        products = session.query(Product).order_by(Product.id.asc()).all()
    return jsonify([serialize_product(product) for product in products]), 200


@app.post("/products")
@jwt_required()
def create_product():
    payload = request.get_json(silent=True) or {}
    validated, error = validate_product_payload(payload)
    if error:
        return jsonify({"error": error}), 400

    enqueue(
        "create",
        {
            "nome": validated["nome"],
            "marca": validated["marca"],
            "valor": float(validated["valor"]),
        },
    )
    return jsonify({"status": "enqueued"}), 202


@app.put("/products/<int:product_id>")
@jwt_required()
def update_product(product_id: int):
    payload = request.get_json(silent=True) or {}
    validated, error = validate_product_payload(payload)
    if error:
        return jsonify({"error": error}), 400

    enqueue(
        "update",
        {
            "id": product_id,
            "nome": validated["nome"],
            "marca": validated["marca"],
            "valor": float(validated["valor"]),
        },
    )
    return jsonify({"status": "enqueued"}), 202


@app.delete("/products/<int:product_id>")
@jwt_required()
def delete_product(product_id: int):
    enqueue("delete", {"id": product_id})
    return jsonify({"status": "enqueued"}), 202


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
