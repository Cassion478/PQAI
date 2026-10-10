import os
import sys
import argparse
import psycopg
from pathlib import Path
from dotenv import load_dotenv

# Ensure the root directory is on the path so we can import config
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.logger import setup_logger

logger = setup_logger("db_migrate")

# Migration definitions for baseline/adoption verification
# Maps migration filename to a list of (table_name, column_name) to verify existence.
MIGRATION_CHECKS = {
    "001_initial_schema.sql": [("papers", None)],
    "002_keyword_search.sql": [("chunks", "content_tsvector")],
    "003_personal_collections.sql": [("collections", None), ("users", None), ("documents", None), ("chunks", "document_id")],
    "004_chunk_pages.sql": [("chunks", "page_numbers")],
    "005_users_password.sql": [("users", "password_hash")],
    "006_document_status.sql": [("documents", "status"), ("documents", "processing_started_at"), ("documents", "processing_owner")],
}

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

def get_connection():
    # psycopg 3 defaults to autocommit=False
    return psycopg.connect(get_conn_info())

def check_object_exists(cur, table_name, column_name=None):
    if column_name is None:
        cur.execute("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = %s)", (table_name,))
        return cur.fetchone()[0]
    else:
        cur.execute("SELECT EXISTS (SELECT FROM information_schema.columns WHERE table_name = %s AND column_name = %s)", (table_name, column_name))
        return cur.fetchone()[0]

def verify_migration_schema(cur, migration_name):
    checks = MIGRATION_CHECKS.get(migration_name, [])
    for table, col in checks:
        if not check_object_exists(cur, table, col):
            return False
    return True

def get_readonly_conn_info():
    load_dotenv()
    ro_database_url = os.getenv("READONLY_DATABASE_URL")
    if ro_database_url:
        return ro_database_url
    
    # Fallback to standard connection but we'll enforce READ ONLY at the session level
    return get_conn_info()

def get_readonly_connection():
    return psycopg.connect(get_readonly_conn_info())

def run_migrations(inspect=False, baseline=False):
    conn = get_connection()
    lock_id = 42424242 # Advisory lock identifier

    try:
        # Acquire advisory lock to prevent concurrent migrations
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", (lock_id,))
            if not cur.fetchone()[0]:
                logger.error("Another migration process is currently running. Exiting.")
                sys.exit(1)
            
            try:
                # Ensure migration table exists (always run this inside its own committed transaction block to ensure visibility)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version VARCHAR PRIMARY KEY,
                        applied_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                conn.commit()

                cur.execute("SELECT version FROM schema_migrations")
                applied = {row[0] for row in cur.fetchall()}

                migrations_dir = Path(__file__).parent / "migrations"
                migration_files = sorted([f.name for f in migrations_dir.glob("*.sql")])

                if inspect:
                    logger.info("--- Migration Inspection ---")
                    for m in migration_files:
                        status = "APPLIED" if m in applied else "PENDING"
                        schema_verified = verify_migration_schema(cur, m)
                        logger.info(f"{m}: {status} | Schema verified: {schema_verified}")
                    
                    untracked = [m for m in applied if m not in migration_files]
                    if untracked:
                        logger.warning(f"Unknown migrations found in database tracker: {untracked}")
                    return

                if baseline:
                    logger.info("--- Baseline Adoption ---")
                    for m in migration_files:
                        if m in applied:
                            logger.info(f"{m} is already tracked.")
                            continue
                        
                        if verify_migration_schema(cur, m):
                            logger.info(f"{m} schema found. Marking as applied.")
                            cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (m,))
                        else:
                            logger.warning(f"{m} schema NOT fully present. Stopping baseline.")
                            break
                    conn.commit()
                    return

                # Normal Migration Execution
                for m_name in migration_files:
                    if m_name in applied:
                        continue

                    # Pre-flight check: If the schema for this migration already exists but it isn't tracked,
                    # we refuse to blindly execute (which would cause DuplicateColumn crashes or worse).
                    if verify_migration_schema(cur, m_name):
                        logger.error(f"Migration {m_name} is NOT tracked, but its schema objects already exist!")
                        logger.error("Run with --inspect to review schema state, and --baseline to adopt existing schema.")
                        sys.exit(1)

                    logger.info(f"Executing migration: {m_name}")
                    migration_path = migrations_dir / m_name
                    with open(migration_path, "r", encoding="utf-8") as f:
                        sql = f.read()

                    # Execute migration and insert tracking record inside a transaction block
                    with conn.transaction():
                        cur.execute(sql)
                        cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (m_name,))
                    
                    logger.info(f"Successfully applied {m_name}")

                # Commit all successfully applied migrations before unlocking
                conn.commit()

            finally:
                # Release the advisory lock safely
                conn.rollback() # Ensure no dangling transaction prevents unlock
                cur.execute("SELECT pg_advisory_unlock(%s)", (lock_id,))
                conn.commit()
    except Exception as e:
        logger.error(f"Migration process failed: {e}")
        conn.rollback()
        sys.exit(1)
    finally:
        conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PQAI Database Migration Runner")
    parser.add_argument("--inspect", action="store_true", help="Inspect migration state without modifying the database")
    parser.add_argument("--baseline", action="store_true", help="Mark existing schema as applied in the migration tracker")
    args = parser.parse_args()
    
    run_migrations(inspect=args.inspect, baseline=args.baseline)
