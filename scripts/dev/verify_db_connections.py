"""
验证数据库连接状态
检查PostgreSQL、Redis、Qdrant连接是否正常
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.core.config import get_config


async def verify_postgres_connection():
    """验证PostgreSQL连接"""
    print("=== 验证PostgreSQL连接 ===\n")
    
    try:
        import asyncpg
        config = get_config()
        pg_config = config.postgres
        
        print(f"PostgreSQL配置:")
        print(f"  主机: {pg_config.host}")
        print(f"  端口: {pg_config.port}")
        print(f"  数据库: {pg_config.database}")
        print(f"  用户: {pg_config.user}")
        
        conn = await asyncpg.connect(
            host=pg_config.host,
            port=pg_config.port,
            database=pg_config.database,
            user=pg_config.user,
            password=pg_config.password
        )
        
        # 测试查询
        result = await conn.fetchval("SELECT 1")
        await conn.close()
        
        if result == 1:
            print("✅ PostgreSQL连接正常")
            
            # 检查表是否存在
            conn = await asyncpg.connect(
                host=pg_config.host,
                port=pg_config.port,
                database=pg_config.database,
                user=pg_config.user,
                password=pg_config.password
            )
            
            tables = await conn.fetch("""
                SELECT table_name FROM information_schema.tables 
                WHERE table_schema = 'public' AND table_name = 'mid_term_logs'
            """)
            
            await conn.close()
            
            if tables:
                print("✅ mid_term_logs表存在")
                
                # 查询数据量
                conn = await asyncpg.connect(
                    host=pg_config.host,
                    port=pg_config.port,
                    database=pg_config.database,
                    user=pg_config.user,
                    password=pg_config.password
                )
                
                count = await conn.fetchval("SELECT COUNT(*) FROM mid_term_logs")
                await conn.close()
                
                print(f"   表中数据量: {count} 条记录")
                return True
            else:
                print("❌ mid_term_logs表不存在")
                return False
                
    except Exception as e:
        print(f"❌ PostgreSQL连接失败: {e}")
        return False


async def verify_redis_connection():
    """验证Redis连接"""
    print("\n=== 验证Redis连接 ===\n")
    
    try:
        import redis.asyncio as redis
        config = get_config()
        redis_config = config.redis
        
        print(f"Redis配置:")
        print(f"  主机: {redis_config.host}")
        print(f"  端口: {redis_config.port}")
        print(f"  数据库: {redis_config.db}")
        
        client = redis.Redis(
            host=redis_config.host,
            port=redis_config.port,
            db=redis_config.db,
            decode_responses=True
        )
        
        # 测试连接
        await client.ping()
        await client.close()
        
        print("✅ Redis连接正常")
        return True
        
    except Exception as e:
        print(f"❌ Redis连接失败: {e}")
        return False


async def verify_qdrant_connection():
    """验证Qdrant连接"""
    print("\n=== 验证Qdrant连接 ===\n")
    
    try:
        import requests
        config = get_config()
        qdrant_config = config.qdrant
        
        print(f"Qdrant配置:")
        print(f"  主机: {qdrant_config.host}")
        print(f"  端口: {qdrant_config.port}")
        
        base_url = f"http://{qdrant_config.host}:{qdrant_config.port}"
        
        # 检查集合
        response = requests.get(f"{base_url}/collections/memory_vectors", timeout=5)
        
        if response.status_code == 200:
            print("✅ Qdrant连接正常")
            
            # 获取集合信息
            collection_info = response.json()
            points_count = collection_info.get('result', {}).get('points_count', 0)
            print(f"   memory_vectors集合点数: {points_count}")
            
            return True
        else:
            print(f"❌ Qdrant集合查询失败: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Qdrant连接失败: {e}")
        return False


async def check_data_persistence():
    """检查数据持久化情况"""
    print("\n=== 检查数据持久化情况 ===\n")
    
    try:
        import asyncpg
        config = get_config()
        pg_config = config.postgres
        
        conn = await asyncpg.connect(
            host=pg_config.host,
            port=pg_config.port,
            database=pg_config.database,
            user=pg_config.user,
            password=pg_config.password
        )
        
        # 查询最近的数据
        recent_events = await conn.fetch("""
            SELECT event_id, agent_name, workspace_id, source_text, created_at
            FROM mid_term_logs 
            ORDER BY created_at DESC 
            LIMIT 5
        """)
        
        await conn.close()
        
        if recent_events:
            print(f"✅ 找到 {len(recent_events)} 条最近的记录:")
            for i, event in enumerate(recent_events, 1):
                print(f"  {i}. {event['source_text'][:50]}...")
                print(f"     智能体: {event['agent_name']}, 工作空间: {event['workspace_id']}")
                print(f"     时间: {event['created_at']}")
        else:
            print("❌ 数据库中没有记录")
            print("   这解释了为什么查询总是返回0个记忆块！")
            
    except Exception as e:
        print(f"❌ 查询数据失败: {e}")


async def main():
    """主验证函数"""
    print("🔍 验证数据库连接状态\n")
    print("=" * 60)
    
    # 验证各个数据库连接
    postgres_ok = await verify_postgres_connection()
    redis_ok = await verify_redis_connection()
    qdrant_ok = await verify_qdrant_connection()
    
    # 检查数据持久化
    await check_data_persistence()
    
    print("\n" + "=" * 60)
    print("连接状态总结:")
    print(f"PostgreSQL: {'✅ 正常' if postgres_ok else '❌ 异常'}")
    print(f"Redis: {'✅ 正常' if redis_ok else '❌ 异常'}")
    print(f"Qdrant: {'✅ 正常' if qdrant_ok else '❌ 异常'}")
    
    if postgres_ok and redis_ok and qdrant_ok:
        print("\n✅ 所有数据库连接正常，系统应该可以正常工作")
    else:
        print("\n❌ 部分数据库连接异常，需要检查配置")


if __name__ == "__main__":
    asyncio.run(main())
