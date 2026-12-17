"""
Konfigurasi KosanHub. Semua nilai rahasia dibaca dari environment (.env), tidak ditulis di kode.
"""
import hashlib
import os
import secrets
import ssl
from datetime import timedelta
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()  # baca .env lokal bila ada; env dari container/Azure tetap menang


def _env_flag(name, default=None):
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    val = raw.strip().lower()
    if val in ("1", "true", "yes", "on", "required"):
        return True
    if val in ("0", "false", "no", "off", "disabled"):
        return False
    return default


def _database_uri():
    # DATABASE_URL (jika ada) menang, mis. untuk Azure di Tubes 2.
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    user = quote_plus(os.getenv("DB_USER", "kosanhub"))
    password = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "kosanhub")
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


def _ssl_context():
    """Buat SSLContext untuk koneksi MySQL terenkripsi (wajib di Azure Flexible Server)."""
    ca_path = (os.getenv("DB_SSL_CA") or "").strip() or None
    ctx = ssl.create_default_context(cafile=ca_path)
    if _env_flag("DB_SSL_VERIFY", default=True) is False:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _engine_options(uri=None):
    options = {"pool_pre_ping": True, "pool_recycle": 280}
    db_uri = uri if uri is not None else _database_uri()
    if not db_uri.startswith("mysql"):
        return options

    ssl_flag = _env_flag("DB_SSL", default=None)
    ca_path = (os.getenv("DB_SSL_CA") or "").strip()
    is_azure_mysql = ".mysql.database.azure.com" in db_uri.lower()

    # Aktifkan TLS jika DB_SSL=true, DB_SSL_CA diisi, atau host Azure MySQL Flexible Server
    # (kecuali DB_SSL secara eksplisit diset false/0).
    use_ssl = ssl_flag is True or (ssl_flag is None and (bool(ca_path) or is_azure_mysql))
    if use_ssl:
        options["connect_args"] = {"ssl": _ssl_context()}
    return options


def _secret_key():
    # Harus sama di semua worker gunicorn, kalau tidak session login saling tidak valid.
    key = os.getenv("SECRET_KEY")
    if key:
        return key
    db_password = os.getenv("DB_PASSWORD")
    if db_password:
        return hashlib.sha256(f"kosanhub-session:{db_password}".encode()).hexdigest()
    return secrets.token_hex(32)  # tanpa konfigurasi: session hilang tiap restart


class Config:
    SECRET_KEY = _secret_key()
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options(SQLALCHEMY_DATABASE_URI)
    BILL_DUE_DAY = int(os.getenv("BILL_DUE_DAY", "10"))
    WORKER_POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "3"))


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "sqlite://")
    SQLALCHEMY_ENGINE_OPTIONS = {}
