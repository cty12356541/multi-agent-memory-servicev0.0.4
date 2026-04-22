from neo4j import GraphDatabase

# ts1-neo4j on 7688 with neo4j/testpassword
try:
    d = GraphDatabase.driver('bolt://localhost:7688', auth=('neo4j', 'testpassword'))
    s = d.session()
    r = s.run('RETURN 1 AS x')
    print(f"Neo4j connected: {r.single()[0]}")
    
    # Check GDS
    try:
        gds_result = s.run('RETURN gds.version() AS v')
        print(f"GDS version: {gds_result.single()[0]}")
    except Exception as e:
        print(f"GDS not available: {e}")
    
    # List GDS plugins
    try:
        plugins = s.run("CALL dbms.procedures() YIELD name WHERE name STARTS WITH 'gds' RETURN name LIMIT 5")
        results = [r['name'] for r in plugins]
        print(f"GDS procedures (sample): {results}")
    except Exception as e:
        print(f"GDS procedures check: {e}")
    
    s.close()
    d.close()
except Exception as e:
    print(f"Connection failed: {e}")
