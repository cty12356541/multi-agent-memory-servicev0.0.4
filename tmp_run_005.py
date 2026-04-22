import psycopg2

conn = psycopg2.connect(host='localhost', port=5432, dbname='memorydb', user='postgres', password='postgres')
conn.autocommit = True
cur = conn.cursor()

try:
    # Add entity_type column to relational_facts
    cur.execute("ALTER TABLE relational_facts ADD COLUMN IF NOT EXISTS entity_type VARCHAR(100)")
    print("OK: Added entity_type column")

    # Add domain column to relational_facts
    cur.execute("ALTER TABLE relational_facts ADD COLUMN IF NOT EXISTS domain VARCHAR(100)")
    print("OK: Added domain column")

    # Create indexes (adapted table name)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_facts_entity_type ON relational_facts(entity_type) WHERE entity_type IS NOT NULL")
    print("OK: Created idx_facts_entity_type")

    cur.execute("CREATE INDEX IF NOT EXISTS idx_facts_domain ON relational_facts(domain) WHERE domain IS NOT NULL")
    print("OK: Created idx_facts_domain")

    # Add comments
    cur.execute("COMMENT ON COLUMN relational_facts.entity_type IS 'Auto-classified entity type from domain dictionary (e.g. PRODUCT, TECHNOLOGY, EQUIPMENT_SPEC)'")
    cur.execute("COMMENT ON COLUMN relational_facts.domain IS 'Fact domain classification (industrial for dictionary-matched entities, general otherwise)'")
    print("OK: Added column comments")

except Exception as e:
    print(f"FAIL: {e}")

# Verification
print("\n--- Verification ---")
cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='relational_facts' ORDER BY ordinal_position")
cols = cur.fetchall()
print(f"relational_facts columns: {[c[0] for c in cols]}")

cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='relational_facts' AND column_name IN ('entity_type', 'domain')")
special = cur.fetchall()
print(f"entity_type & domain present: {len(special) == 2} -> {[s[0] for s in special]}")

cur.execute("SELECT indexname FROM pg_indexes WHERE tablename='relational_facts'")
idxs = cur.fetchall()
print(f"indexes: {[i[0] for i in idxs]}")

cur.close()
conn.close()
