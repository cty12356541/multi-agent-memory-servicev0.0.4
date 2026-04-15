import asyncio
import os
import sys
import redis
import psycopg2
from qdrant_client import QdrantClient
from neo4j import GraphDatabase

async def reset_all():
    print("Starting database reset...")
    
    # 1. Redis
    try:
        r = redis.Redis(host='localhost', port=6379, db=0)
        r.flushdb()
        print("Redis flushed")
    except Exception as e:
        print(f"Redis flush failed: {e}")

    # 2. Postgres
    try:
        conn = psycopg2.connect(
            host="localhost", port=5432, database="memory_service",
            user="postgres", password="postgres"
        )
        conn.autocommit = True
        cursor = conn.cursor()
        
        # Truncate tables instead of dropping to keep schema
        tables = [
            "mid_term_logs", "long_term_facts", "long_term_relations", 
            "audit_logs", "auth_users", "auth_api_keys", "auth_refresh_tokens"
        ]
        for table in tables:
            try:
                cursor.execute(f"TRUNCATE TABLE {table} CASCADE;")
                print(f"Postgres table {table} truncated")
            except Exception as e:
                print(f"Postgres truncate {table} skipped: {e}")
                
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Postgres reset failed: {e}")

    # 3. Qdrant
    try:
        import httpx
        with httpx.Client(trust_env=False) as client:
            resp = client.get("http://localhost:6333/collections")
            if resp.status_code == 200:
                collections = resp.json().get("result", {}).get("collections", [])
                for c in collections:
                    c_name = c.get("name")
                    client.delete(f"http://localhost:6333/collections/{c_name}")
                    print(f"Qdrant collection {c_name} deleted")
    except Exception as e:
        print(f"Qdrant reset failed: {e}")

    # 4. Neo4j
    try:
        neo4j_driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password"))
        with neo4j_driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
        print("Neo4j graph cleared")
        neo4j_driver.close()
    except Exception as e:
        print(f"Neo4j reset failed: {e}")
        
    print("Database reset complete.")

if __name__ == "__main__":
    asyncio.run(reset_all())
