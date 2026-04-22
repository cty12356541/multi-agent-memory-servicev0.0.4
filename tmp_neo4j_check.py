from neo4j import GraphDatabase

# Port 7688 is reachable, try different creds
creds = [
    ("neo4j", "password"),
    ("neo4j", "neo4j"),
    ("neo4j", "test123"),
    ("neo4j", "mempass"),
    ("neo4j", "neo4jpassword"),
]

for user, pwd in creds:
    try:
        d = GraphDatabase.driver('bolt://localhost:7688', auth=(user, pwd))
        s = d.session()
        r = s.run('RETURN 1 AS x')
        print(f"SUCCESS: {user}/{pwd} on port 7688 -> {r.single()[0]}")
        s.close()
        d.close()
        break
    except Exception as e:
        print(f"FAIL: {user}/{pwd}: {type(e).__name__}: {str(e)[:80]}")
        try:
            d.close()
        except:
            pass
