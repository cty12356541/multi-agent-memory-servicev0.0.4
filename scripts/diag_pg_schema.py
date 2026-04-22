"""Check PG table schemas to ensure they match what the service expects."""
import asyncio, asyncpg, sys
sys.stdout.reconfigure(encoding='utf-8')

async def check():
    conn = await asyncpg.connect(
        host='localhost', port=5433,
        user='memuser', password='mempass',
        database='memorydb'
    )

    # Check mid_term_logs schema
    cols = await conn.fetch("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'mid_term_logs'
        ORDER BY ordinal_position
    """)
    print("=== mid_term_logs schema ===")
    for c in cols:
        print(f"  {c['column_name']}: {c['data_type']} (nullable={c['is_nullable']})")

    # Check sample data
    rows = await conn.fetch("SELECT * FROM mid_term_logs LIMIT 2")
    print("\n=== mid_term_logs sample ===")
    for r in rows:
        d = dict(r)
        for k, v in d.items():
            val_str = str(v)[:80] if v else 'NULL'
            print(f"  {k}: {val_str}")
        print()

    # Check facts schema
    cols2 = await conn.fetch("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'facts'
        ORDER BY ordinal_position
    """)
    print("=== facts schema ===")
    for c in cols2:
        print(f"  {c['column_name']}: {c['data_type']} (nullable={c['is_nullable']})")

    # Sample facts
    rows2 = await conn.fetch("SELECT * FROM facts LIMIT 3")
    print("\n=== facts sample ===")
    for r in rows2:
        d = dict(r)
        for k, v in d.items():
            val_str = str(v)[:80] if v else 'NULL'
            print(f"  {k}: {val_str}")
        print()

    await conn.close()

asyncio.run(check())
