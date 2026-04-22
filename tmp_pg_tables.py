import psycopg2

conn = psycopg2.connect(host='localhost', port=5432, dbname='memorydb', user='postgres', password='postgres')
conn.autocommit = True
cur = conn.cursor()

# List all tables
cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
tables = cur.fetchall()
print(f"All tables: {[t[0] for t in tables]}")

# Check if 'facts' or 'relational_facts' exists
for tname in ['facts', 'relational_facts']:
    cur.execute(f"SELECT column_name FROM information_schema.columns WHERE table_name='{tname}' ORDER BY ordinal_position")
    cols = cur.fetchall()
    if cols:
        print(f"\n{tname} columns: {[c[0] for c in cols]}")

cur.close()
conn.close()
