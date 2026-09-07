import os
import sys
import psycopg
from pathlib import Path
from dotenv import load_dotenv

# Ensure the root directory is on the path so we can import config
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.logger import setup_logger

logger = setup_logger("db_migrate")

def get_connection():
    load_dotenv()
    db_user = os.getenv("DB_USER", "postgres")
    db_password = os.getenv("DB_PASSWORD", "")
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("DB_NAME", "paperquery_db")
    conn_info = f"dbname={db_name} user={db_user} password={db_password} host={db_host} port={db_port}"
    return psycopg.connect(conn_info)

def run_migrations():
    migrations_dir = Path(__file__).resolve().parent / "migrations"
    sql_files = sorted(migrations_dir.glob("*.sql"))
    
    if not sql_files:
        logger.warning("No migration files found.")
        return

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                for sql_file in sql_files:
                    logger.info(f"Executing migration: {sql_file.name}")
                    with open(sql_file, "r", encoding="utf-8") as f:
                        sql_commands = f.read()
                    cur.execute(sql_commands)
                conn.commit()
                logger.info("All migrations executed successfully.")
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    run_migrations()
