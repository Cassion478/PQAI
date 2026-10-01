import os
import sys
import psycopg
from pathlib import Path
from dotenv import load_dotenv

# Ensure the root directory is on the path so we can import config
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.logger import setup_logger

logger = setup_logger("db_migrate")

def get_conn_info():
    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    db_user = os.getenv("DB_USER", "postgres")
    db_password = os.getenv("DB_PASSWORD", "")
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("DB_NAME", "paperquery_db")
    return f"dbname={db_name} user={db_user} password={db_password} host={db_host} port={db_port}"

def get_readonly_conn_info():
    load_dotenv()
    ro_database_url = os.getenv("READONLY_DATABASE_URL")
    if ro_database_url:
        return ro_database_url

    ro_user = os.getenv("DB_READONLY_USER")
    ro_pass = os.getenv("DB_READONLY_PASSWORD")
    if ro_user and ro_pass:
        db_host = os.getenv("DB_HOST", "localhost")
        db_port = os.getenv("DB_PORT", "5432")
        db_name = os.getenv("DB_NAME", "paperquery_db")
        return f"dbname={db_name} user={ro_user} password={ro_pass} host={db_host} port={db_port}"
    return get_conn_info()

def get_connection():
    return psycopg.connect(get_conn_info())

def get_readonly_connection():
    return psycopg.connect(get_readonly_conn_info())

def run_migrations():
    conn = get_connection()
    conn.autocommit = True

    try:
        with conn.cursor() as cur:
            # Create migration tracking table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR PRIMARY KEY,
                    applied_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Seed tracking table if database is already initialized (Day 1/2)
            cur.execute("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'papers')")
            if cur.fetchone()[0]:
                cur.execute("INSERT INTO schema_migrations (version) VALUES ('001_initial_schema.sql') ON CONFLICT DO NOTHING")

            # Get applied migrations
            cur.execute("SELECT version FROM schema_migrations")
            applied = {row[0] for row in cur.fetchall()}

            migrations_dir = Path(__file__).parent / "migrations"
            migration_files = sorted(migrations_dir.glob("*.sql"))

            for migration_file in migration_files:
                if migration_file.name in applied:
                    continue

                logger.info(f"Executing migration: {migration_file.name}")
                with open(migration_file, "r", encoding="utf-8") as f:
                    sql = f.read()

                try:
                    cur.execute(sql)
                    cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (migration_file.name,))
                    logger.info(f"Successfully applied {migration_file.name}")
                except Exception as e:
                    logger.error(f"Migration failed: {e}")
                    raise
    except Exception as e:
        logger.error(f"Migration process failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    run_migrations()
