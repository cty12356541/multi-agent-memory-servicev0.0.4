"""Quick diagnostic: check Neo4j node and relationship state."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
from neo4j import GraphDatabase

driver = GraphDatabase.driver('bolt://localhost:7688', auth=('neo4j', 'testpassword'))
with driver.session(database='neo4j') as session:
    # Count nodes
    r = session.run('MATCH (n) RETURN count(n) as cnt')
    cnt = r.single()['cnt']
    print(f'Total nodes: {cnt}')

    # Count relationships
    r = session.run('MATCH ()-[r]->() RETURN count(r) as cnt')
    cnt = r.single()['cnt']
    print(f'Total relationships: {cnt}')

    # Sample nodes
    print('\n--- Sample nodes ---')
    r = session.run('MATCH (n) RETURN n.name as name, labels(n) as labels, n.node_id as node_id LIMIT 15')
    for rec in r:
        print(f'  Node: name={rec["name"]}, labels={rec["labels"]}, node_id={rec["node_id"]}')

    # Sample relationships
    print('\n--- Sample relationships ---')
    r = session.run('MATCH (a)-[r]->(b) RETURN a.name as from_name, type(r) as rel_type, b.name as to_name LIMIT 15')
    for rec in r:
        print(f'  Rel: {rec["from_name"]} -[{rec["rel_type"]}]-> {rec["to_name"]}')

driver.close()
print('\nDone.')
