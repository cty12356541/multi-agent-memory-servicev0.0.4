import asyncio
import sys
import uuid
sys.path.append('.')

async def test_redis_store():
    """测试 Redis Store 真实连接"""
    from app.stores.short_term.redis_store import RedisShortTermStore
    from app.domain.memory_objects import ShortTermMemory
    
    config = {"host": "localhost", "port": 6379, "db": 0}
    store = RedisShortTermStore(config)
    
    memory = ShortTermMemory(
        session_id=f"test-{uuid.uuid4().hex[:8]}",
        task_id="test-task",
        content="Test Redis real connection",
        namespace="test"
    )
    
    result = await store.set("test:real:redis", memory, ttl_seconds=60)
    if result:
        retrieved = await store.get("test:real:redis")
        if retrieved and "Test Redis real connection" in retrieved.content:
            print("✅ Redis Store: 真实数据库连接成功")
            return True
    
    print("❌ Redis Store: 真实数据库连接失败")
    return False

async def test_postgres_log_store():
    """测试 PostgreSQL Log Store 真实连接"""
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
    
    event = MidTermLogEvent(
        event_type=EventType.GOAL_RECEIVED,
        content="Test PostgreSQL Log Store real connection",
        source=MemorySource.USER_INPUT,
        confidence=1.0,
        created_at=datetime.now(),
        namespace="test",
        metadata={
            "event_id": f"test_pg_{uuid.uuid4().hex[:8]}",
            "tenant_id": "default",
            "workspace_id": "test",
            "agent_name": "test_agent"
        }
    )
    
    result = await store.append(event)
    if result:
        event_id = event.metadata["event_id"]
        events = await store.query(filters={"event_id": event_id}, limit=1)
        if events and "Test PostgreSQL Log Store real connection" in events[0].content:
            print("✅ PostgreSQL Log Store: 真实数据库连接成功")
            return True
    
    print("❌ PostgreSQL Log Store: 真实数据库连接失败")
    return False

async def test_postgres_relational_store():
    """测试 PostgreSQL Relational Store 真实连接"""
    from app.stores.long_term_relational.postgres_fact_store import PostgresRelationalStore
    from app.domain.memory_objects import LongTermRelationalMemory, MemorySource
    from datetime import datetime
    
    config = {
        "host": "localhost",
        "port": 5432,
        "database": "memory_service",
        "user": "postgres",
        "password": "postgres"
    }
    store = PostgresRelationalStore(config)
    
    fact = LongTermRelationalMemory(
        content="Test Relational Store real connection",
        source=MemorySource.USER_INPUT,
        confidence=1.0,
        created_at=datetime.now(),
        namespace="test",
        metadata={"test": True},
        entity_id=f"test_entity_{uuid.uuid4().hex[:8]}",
        attribute="test_attr",
        value="test_value",
        version=1,
        is_active=True
    )
    
    result = await store.upsert_fact(fact)
    if result:
        results = await store.query_facts({
            "entity_id": fact.entity_id,
            "attribute": "test_attr"
        })
        if results and "Test Relational Store real connection" in results[0].content:
            print("✅ PostgreSQL Relational Store: 真实数据库连接成功")
            return True
    
    print("❌ PostgreSQL Relational Store: 真实数据库连接失败")
    return False

async def test_qdrant_store():
    """测试 Qdrant Store 真实连接"""
    try:
        import requests
        response = requests.get('http://localhost:6333/')
        if response.status_code == 200:
            print("✅ Qdrant Store: HTTP 连接成功")
            return True
    except Exception as e:
        print(f"❌ Qdrant Store: 连接失败 - {e}")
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
        print("✅ Neo4j Store: 真实数据库连接成功")
        return True
    except Exception as e:
        print(f"❌ Neo4j Store: 连接失败 - {e}")
    return False

async def main():
    print("🔍 测试所有 Store 的真实数据库连接...\n")
    
    results = {
        "Redis Store": await test_redis_store(),
        "PostgreSQL Log Store": await test_postgres_log_store(),
        "PostgreSQL Relational Store": await test_postgres_relational_store(),
        "Qdrant Store": await test_qdrant_store(),
        "Neo4j Store": await test_neo4j_store()
    }
    
    print(f"\n{'='*60}")
    print(f"📊 最终测试结果:")
    print(f"{'='*60}")
    
    for store, status in results.items():
        icon = "✅" if status else "❌"
        status_text = "成功" if status else "失败"
        print(f"{icon} {store}: {status_text}")
    
    print(f"{'='*60}")
    success_count = sum(1 for v in results.values() if v)
    total_count = len(results)
    print(f"总计: {success_count}/{total_count} Store 连接成功")
    
    if all(results.values()):
        print("\n🎉 所有 Store 已成功连接到真实数据库！")
    else:
        print("\n⚠️ 部分 Store 使用内存回退模式")
    
    return all(results.values())

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
