import json
import os
import time
import traceback
from decimal import Decimal

import bcrypt
import redis
from sqlalchemy import Column, DateTime, Integer, Numeric, String, create_engine, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+psycopg2://{os.getenv('POSTGRES_USER', 'postgres')}:{os.getenv('POSTGRES_PASSWORD', 'postgres')}@postgres:5432/{os.getenv('POSTGRES_DB', 'products_db')}",
)
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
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


engine = create_db_engine_with_retry()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
redis_client = create_redis_client_with_retry()
Base.metadata.create_all(bind=engine)


# Mantém seed consistente mesmo se backend ainda não inicializou.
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


seed_admin_user()


def process_message(raw_message: str) -> None:
    payload = json.loads(raw_message)
    op = payload.get("op")
    data = payload.get("data") or {}
    product_id = data.get("id")

    with SessionLocal() as session:
        if op == "create":
            product = Product(
                nome=str(data.get("nome", "")),
                marca=str(data.get("marca", "")),
                valor=Decimal(str(data.get("valor", 0))),
            )
            session.add(product)
            session.commit()
            product_id = product.id
        elif op == "update":
            product = session.get(Product, product_id)
            if product is not None:
                product.nome = str(data.get("nome", product.nome))
                product.marca = str(data.get("marca", product.marca))
                product.valor = Decimal(str(data.get("valor", product.valor)))
                session.commit()
        elif op == "delete":
            product = session.get(Product, product_id)
            if product is not None:
                session.delete(product)
                session.commit()
        else:
            raise ValueError("invalid op")

    processed_id = product_id if product_id is not None else "n/a"
    print(f"processed op={op} id={processed_id}", flush=True)


def run_worker() -> None:
    while True:
        op = "unknown"
        try:
            result = redis_client.blpop(QUEUE_KEY, timeout=5)
            if result is None:
                continue

            _, raw_message = result
            payload_preview = json.loads(raw_message)
            op = payload_preview.get("op", "unknown")
            process_message(raw_message)
        except Exception as exc:
            print(f"error op={op} msg={exc}", flush=True)
            traceback.print_exc()


if __name__ == "__main__":
    run_worker()
