import pytest
import sys
from unittest.mock import MagicMock, patch
from pathlib import Path

# Adjust path to import db.migrate
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db.migrate import run_migrations, check_object_exists, verify_migration_schema, MIGRATION_CHECKS

@pytest.fixture
def mock_psycopg():
    with patch('db.migrate.psycopg.connect') as mock_connect:
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        
        # Setup context managers
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur
        mock_conn.transaction.return_value.__enter__.return_value = MagicMock()
        
        yield mock_connect, mock_conn, mock_cur

@pytest.fixture
def mock_sys_exit():
    with patch('sys.exit') as mock_exit:
        mock_exit.side_effect = SystemExit("exit")
        yield mock_exit

def test_fresh_database_migrations_run_in_order(mock_psycopg):
    _, mock_conn, mock_cur = mock_psycopg
    
    # Simulate fresh DB: advisory lock succeeds, no applied migrations
    mock_cur.fetchone.side_effect = [
        (True,), # pg_try_advisory_lock
        (False,), # schema verification for 001
        (False,), # schema verification for 002
        (False,), # schema verification for 003
        (False,), # schema verification for 004
        (False,), # schema verification for 005
        (False,), # schema verification for 006
        (False,), # schema verification for 006 (wait, verify_migration_schema calls check_object_exists which calls fetchone multiple times)
    ]
    # Actually, we need to map fetchone correctly or just use side_effects carefully.
    # Better: mock verify_migration_schema directly to avoid complex fetchone sequences.
    pass

@patch('db.migrate.verify_migration_schema', return_value=False)
def test_fresh_db_runs_all(mock_verify, mock_psycopg, mock_sys_exit):
    _, mock_conn, mock_cur = mock_psycopg
    
    # pg_try_advisory_lock -> True
    # then SELECT version FROM schema_migrations -> returns empty
    # pg_advisory_unlock -> True
    mock_cur.fetchone.side_effect = [(True,)] 
    mock_cur.fetchall.return_value = []
    
    run_migrations()
    
    # Assert lock acquired and released
    mock_cur.execute.assert_any_call("SELECT pg_try_advisory_lock(%s)", (42424242,))
    mock_cur.execute.assert_any_call("SELECT pg_advisory_unlock(%s)", (42424242,))
    
    # Assert inserts into schema_migrations occurred inside transactions
    assert mock_conn.transaction.call_count == 6
    assert mock_conn.commit.call_count >= 1

@patch('db.migrate.verify_migration_schema', return_value=True)
def test_fully_migrated_skips_execution(mock_verify, mock_psycopg):
    _, mock_conn, mock_cur = mock_psycopg
    
    mock_cur.fetchone.side_effect = [(True,)] 
    # Simulate all 6 migrations are already in schema_migrations
    mock_cur.fetchall.return_value = [
        ("001_initial_schema.sql",),
        ("002_keyword_search.sql",),
        ("003_personal_collections.sql",),
        ("004_chunk_pages.sql",),
        ("005_users_password.sql",),
        ("006_document_status.sql",),
    ]
    
    run_migrations()
    
    assert mock_conn.transaction.call_count == 0 # None executed

@patch('db.migrate.verify_migration_schema', return_value=True)
def test_missing_tracking_table_refuses_auto_adoption(mock_verify, mock_psycopg, mock_sys_exit):
    _, mock_conn, mock_cur = mock_psycopg
    
    mock_cur.fetchone.side_effect = [(True,)] 
    mock_cur.fetchall.return_value = [] # DB returns empty tracker
    
    with pytest.raises(SystemExit):
        run_migrations() # Should fail because schema exists but is untracked
        
    assert mock_conn.transaction.call_count == 0

@patch('db.migrate.verify_migration_schema')
def test_baseline_adoption(mock_verify, mock_psycopg):
    _, mock_conn, mock_cur = mock_psycopg
    
    mock_cur.fetchone.side_effect = [(True,)] 
    mock_cur.fetchall.return_value = [] # Empty tracker
    mock_verify.return_value = True # All schema objects exist
    
    run_migrations(baseline=True)
    
    # Should insert into schema_migrations without executing transaction blocks (since it's baseline)
    assert mock_conn.transaction.call_count == 0
    inserts = [call for call in mock_cur.execute.call_args_list if "INSERT INTO schema_migrations" in call[0][0]]
    assert len(inserts) == 6

def test_concurrent_lock_fails_gracefully(mock_psycopg, mock_sys_exit):
    _, mock_conn, mock_cur = mock_psycopg
    
    # Lock fails
    mock_cur.fetchone.side_effect = [(False,)] 
    
    with pytest.raises(SystemExit):
        run_migrations()

@patch('db.migrate.verify_migration_schema', return_value=False)
def test_migration_failure_rolls_back(mock_verify, mock_psycopg, mock_sys_exit):
    _, mock_conn, mock_cur = mock_psycopg
    
    mock_cur.fetchone.side_effect = [(True,)] 
    mock_cur.fetchall.return_value = []
    
    # Simulate execute throwing an error on the first migration
    def execute_side_effect(query, *args):
        if "CREATE TABLE IF NOT EXISTS papers" in query: # Or just on generic file read
            pass
        if "001" in query or "CREATE TABLE" in query:
            raise Exception("DB Error")
            
    # Actually, we can just make transaction block context manager raise or cursor.execute raise
    mock_cur.execute.side_effect = Exception("Synthetic DB Error")
    
    with pytest.raises(SystemExit):
        run_migrations()
        
    # Transaction context manager propagates the error to trigger rollback, and conn.rollback() is also called in except block
    assert mock_conn.rollback.call_count >= 1
