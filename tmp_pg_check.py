import psycopg2

configs = [
    {"host": "localhost", "port": 5432, "dbname": "memorydb", "user": "postgres", "password": "postgres"},
    {"host": "localhost", "port": 5433, "dbname": "memory_service", "user": "postgres", "password": "postgres"},
    {"host": "localhost", "port": 5432, "dbname": "memory_service", "user": "postgres", "password": "postgres"},
    {"host": "localhost", "port": 5433, "dbname": "memorydb", "user": "postgres", "password": "postgres"},
]

for cfg in configs:
    try:
        conn = psycopg2.connect(**cfg)
        print(f"CONNECTED: port={cfg['port']}, db={cfg['dbname']}")
        cur = conn.cursor()
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name='facts'")
        tables = cur.fetchall()
        print(f"  facts table exists: {len(tables) > 0}")
        if tables:
            cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='facts' ORDER BY ordinal_position")
            cols = cur.fetchall()
            print(f"  facts columns: {[c[0] for c in cols]}")
        conn.close()
        break
    except Exception as e:
        print(f"FAILED: port={cfg['port']}, db={cfg['dbname']}: {e}")
