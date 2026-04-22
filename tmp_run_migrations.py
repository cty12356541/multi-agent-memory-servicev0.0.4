import psycopg2
import os

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), 'migrations', 'postgres')
conn = psycopg2.connect(host='localhost', port=5432, dbname='memorydb', user='postgres', password='postgres')
conn.autocommit = True

migration_files = [
    '001_mid_term_logs.sql',
    '002_long_term_relational.sql',
    '002a_relational_facts.sql',
    '003_audit_tables.sql',
    '004_auth_tables.sql',
    '005_fact_classification.sql',
]

cur = conn.cursor()
for mf in migration_files:
    path = os.path.join(MIGRATIONS_DIR, mf)
    if not os.path.exists(path):
        print(f"SKIP (not found): {mf}")
        continue
    with open(path, 'r', encoding='utf-8') as f:
        sql = f.read()
    try:
        cur.execute(sql)
        print(f"OK: {mf}")
    except Exception as e:
        print(f"FAIL: {mf}: {e}")

# Verify facts table has entity_type and domain columns
print("\n--- Verification ---")
cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='facts' ORDER BY ordinal_position")
cols = cur.fetchall()
print(f"facts columns: {[c[0] for c in cols]}")

cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='facts' AND column_name IN ('entity_type', 'domain')")
special_cols = cur.fetchall()
print(f"entity_type & domain columns: {[c[0] for c in special_cols]}")

# Check indexes
cur.execute("SELECT indexname FROM pg_indexes WHERE tablename='facts'")
indexes = cur.fetchall()
print(f"facts indexes: {[i[0] for i in indexes]}")

cur.close()
conn.close()
