import asyncio
import sys
sys.path.append('.')

async def test_redis_store():
    """测试 Redis Store 真实连接"""
    from app.stores.short_term.redis_store import RedisShortTermStore
    from app.domain.memory_objects import ShortTermMemory
    from datetime import datetime
    
    config = {"host": "localhost", "port": 6379, "db": 0}
    store = RedisShortTermStore(config)
    
    memory = ShortTermMemory(
        session_id="test-session",
        task_id="test-task",
        content="Test Redis real connection",
        namespace="test"
    )
    
    result = await store.set("test:real:redis", memory, ttl_seconds=60)
    if result:
        retrieved = await store.get("test:real:redis")
        if retrieved and "Test Redis real connection" in retrieved.content:
            print("✅ Redis Store 真实连接成功")
            return True
        else:
            print("❌ Redis Store 无法检索数据")
            return False
    else:
        print("❌ Redis Store 无法存储数据")
        return False

async def test_postgres_store():
    """测试 PostgreSQL Store 真实连接"""
    from app.stores.mid_term.postgres_log_store import PostgresMidTermLogStore
    from app.domain.memory_objects import MidTermLogEvent, EventType, MemorySource
    from datetime import datetime
    
    config = {
        "host": "localhost",
        "port": 5432,
        "database": "memory_service",
        "user": "postgres",
        "password": "postgres"
    }
    store = PostgresMidTermLogStore(config)
    
    import uuid
    event = MidTermLogEvent(
        event_type=EventType.GOAL_RECEIVED,
        content="Test PostgreSQL real connection",
        source=MemorySource.USER_INPUT,
        confidence=1.0,
        created_at=datetime.now(),
        namespace="test",
        metadata={
            "event_id": f"test_pg_real_{uuid.uuid4().hex[:8]}",
            "tenant_id": "default",
            "workspace_id": "test",
            "agent_name": "test_agent"
        }
    )
    
    result = await store.append(event)
    if result:
        event_id = event.metadata["event_id"]
        events = await store.query(filters={"event_id": event_id}, limit=1)
        if events and "Test PostgreSQL real connection" in events[0].content:
            print("✅ PostgreSQL Store 真实连接成功")
            return True
        else:
            print("❌ PostgreSQL Store 无法检索数据")
            return False
    else:
        print("❌ PostgreSQL Store 无法存储数据")
        return False

async def test_qdrant_store():
    """测试 Qdrant Store 真实连接"""
    try:
        import requests
        response = requests.get('http://localhost:6333/')
        if response.status_code == 200:
            print("✅ Qdrant Store HTTP 连接成功")
            return True
        else:
            print(f"❌ Qdrant HTTP 状态: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Qdrant Store 连接失败: {e}")
        return False

async def test_neo4j_store():
    """测试 Neo4j Store 真实连接"""
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password"))
        with driver.session() as session:
            result = session.run("RETURN 1 AS num")
            value = result.single()["num"]
        driver.close()
        print("✅ Neo4j Store 连接成功")
        return True
    except Exception as e:
        print(f"❌ Neo4j Store 连接失败: {e}")
        return False

async def main():
    print("🔍 测试真实数据库连接...\n")
    
    results = {
        "Redis": await test_redis_store(),
        "PostgreSQL": await test_postgres_store(),
        "Qdrant": await test_qdrant_store(),
        "Neo4j": await test_neo4j_store()
    }
    
    print(f"\n📊 测试结果:")
    print(f"{'='*40}")
    for db, status in results.items():
        icon = "✅" if status else "❌"
        print(f"{icon} {db}: {'成功' if status else '失败'}")
    
    print(f"{'='*40}")
    success_count = sum(1 for v in results.values() if v)
    print(f"总计: {success_count}/{len(results)} 数据库连接成功")
    
    return all(results.values())

if __name__ == "__main__":
    asyncio.run(main())
