"""
Database setup using SQLAlchemy and SQLite.
Configured with WAL mode and foreign key support.
"""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session
from app.config import settings

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    pool_pre_ping=True
)

# Enable foreign keys and WAL mode for SQLite
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def apply_schema_migrations(eng):
    """Safely apply schema migrations for new columns without data loss."""
    try:
        with eng.connect() as conn:
            cursor = conn.connection.cursor()
            cursor.execute("PRAGMA table_info(allotment_checks)")
            columns = [row[1] for row in cursor.fetchall()]
            
            new_cols = [
                ("registrar_id", "INTEGER"),
                ("server_attempted", "VARCHAR(200)"),
                ("successful_server", "VARCHAR(200)"),
                ("attempt_count", "INTEGER DEFAULT 1"),
                ("started_at", "DATETIME"),
                ("completed_at", "DATETIME"),
            ]
            for col_name, col_type in new_cols:
                if columns and col_name not in columns:
                    cursor.execute(f"ALTER TABLE allotment_checks ADD COLUMN {col_name} {col_type}")
            conn.connection.commit()
            cursor.close()
    except Exception:
        pass

