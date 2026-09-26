import sys

with open('api/app.py', 'r') as f:
    code = f.read()

# I will locate the end block
end_str = """
        span.end()
        span.emit()
        raise HTTPException(status_code=500, detail="Internal server error")
        # Bootstap default_api_user
        bootstrap_password = os.getenv("PQAI_DEFAULT_USER_PASSWORD")
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, password_hash FROM users WHERE username = 'default_api_user'")
                user = cur.fetchone()
                if user:
                    user_id, pw_hash = user
                    if not pw_hash:
                        if not bootstrap_password:
                            raise RuntimeError("PQAI_DEFAULT_USER_PASSWORD must be set to bootstrap default_api_user")
                        hashed = hash_password(bootstrap_password)
                        cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (hashed, user_id))
                        conn.commit()
                        logger.info("Bootstrapped default_api_user password.")
"""

clean_end_str = """
        span.end()
        span.emit()
        raise HTTPException(status_code=500, detail="Internal server error")
"""
code = code.replace(end_str, clean_end_str)

bootstrap_block = """
    # Bootstrap default_api_user
    bootstrap_password = os.getenv("PQAI_DEFAULT_USER_PASSWORD")
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, password_hash FROM users WHERE username = 'default_api_user'")
            user = cur.fetchone()
            if user:
                user_id, pw_hash = user
                if not pw_hash:
                    if not bootstrap_password:
                        raise RuntimeError("PQAI_DEFAULT_USER_PASSWORD must be set to bootstrap default_api_user")
                    hashed = hash_password(bootstrap_password)
                    cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (hashed, user_id))
                    conn.commit()
                    logger.info("Bootstrapped default_api_user password.")
    """

lifespan_idx = code.find('logger.info("Application started")')
code = code[:lifespan_idx] + bootstrap_block + code[lifespan_idx:]

with open('api/app.py', 'w') as f:
    f.write(code)
