import psycopg2

# Check port 5432 first - list all tables
try:
    conn = psycopg2.connect(host='localhost', port=5432, dbname='memorydb', user='postgres', password='postgres')
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
    tables = cur.fetchall()
    print(f"Port 5432, db=memorydb tables: {[t[0] for t in tables]}")
    
    # List all databases
    cur.execute("SELECT datname FROM pg_database WHERE datistemplate=false")
    dbs = cur.fetchall()
    print(f"Port 5432 databases: {[d[0] for d in dbs]}")
    conn.close()
except Exception as e:
    print(f"Port 5432 failed: {e}")

# Check port 5433
try:
    conn = psycopg2.connect(host='localhost', port=5433, dbname='memory_service', user='postgres', password='postgres')
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
    tables = cur.fetchall()
    print(f"\nPort 5433, db=memory_service tables: {[t[0] for t in tables]}")
    
    # Check if facts table exists and its columns
    if ('facts',) in tables:
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='facts' ORDER BY ordinal_position")
        cols = cur.fetchall()
        print(f"  facts columns: {[c[0] for c in cols]}")
    conn.close()
except Exception as e:
    print(f"\nPort 5433 failed: {e}")

# Try port 5433 with memorydb
try:
    conn = psycopg2.connect(host='localhost', port=5433, dbname='memorydb', user='postgres', password='postgres')
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
    tables = cur.fetchall()
    print(f"\nPort 5433, db=memorydb tables: {[t[0] for t in tables]}")
    conn.close()
except Exception as e:
    print(f"\nPort 5433, db=memorydb failed: {e}")
