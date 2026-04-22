"""Test: write one memory and verify Neo4j nodes + relationships."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import asyncio
import httpx
import json

API = "http://localhost:8000"
NAMESPACE = "neo4j-debug-1"

async def main():
    async with httpx.AsyncClient(timeout=60) as client:
        # Login
        r = await client.post(f"{API}/api/v1/auth/login", json={
            "username": "e2e_tester", "password": "TestPass123!"
        })
        print(f"Login status: {r.status_code}")
        body = r.json()
        token = body.get("tokens", {}).get("access_token") or body.get("access_token")
        if not token:
            print(f"Login failed: {body}")
            return
        headers = {"Authorization": f"Bearer {token}"}

        # Write one memory with clear entities and relations
        content = "张三是王五的经理，他们在上海浦东新区的科技公司工作"
        r = await client.post(f"{API}/api/v1/memory/write", headers=headers, json={
            "content": content,
            "namespace": NAMESPACE,
            "agent_id": "test-agent",
        })
        data = r.json()
        print(f"Write response status: {r.status_code}")
        print(json.dumps(data, ensure_ascii=False, indent=2))

        # Now check Neo4j directly
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver('bolt://localhost:7688', auth=('neo4j', 'testpassword'))
        with driver.session(database='neo4j') as session:
            # Nodes in this namespace
            r = session.run(
                "MATCH (n {namespace: $ns}) RETURN n.name as name, labels(n) as labels, n.node_id as node_id",
                ns=NAMESPACE
            )
            nodes = list(r)
            print(f"\n--- Nodes in namespace '{NAMESPACE}': {len(nodes)} ---")
            for rec in nodes:
                print(f"  {rec['name']} ({rec['labels']}) node_id={rec['node_id']}")

            # Relationships in this namespace
            r = session.run(
                "MATCH (a)-[r]->(b) WHERE a.namespace = $ns RETURN a.name as from_name, type(r) as rel_type, b.name as to_name",
                ns=NAMESPACE
            )
            rels = list(r)
            print(f"\n--- Relationships in namespace '{NAMESPACE}': {len(rels)} ---")
            for rec in rels:
                print(f"  {rec['from_name']} -[{rec['rel_type']}]-> {rec['to_name']}")

        driver.close()

asyncio.run(main())
