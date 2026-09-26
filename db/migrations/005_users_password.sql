-- 005_users_password.sql
-- Extension F1: Add authentication to users table

-- Add password_hash column (temporarily allow NULL for existing default_api_user)
ALTER TABLE users ADD COLUMN password_hash VARCHAR;

-- Note: The python application handles bootstrapping the default_api_user
-- credential via environment variables to avoid committing plaintext or known hashes.
