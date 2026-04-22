"""验证 Neo4j 关系修复：写入 → 检查节点和关系数量"""
import asyncio
import sys
import os
sys.stdout.reconfigure(encoding='utf-8')

# 确保能导入项目模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', 'configs', '.env'))

from neo4j import AsyncGraphDatabase


NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7688")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "testpassword")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")

TEST_NAMESPACE = "neo4j-fix-test"


async def check_neo4j():
    driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        async with driver.session(database=NEO4J_DATABASE) as session:
            # 检查该命名空间的节点数
            result = await session.run(
                "MATCH (n {namespace: $ns}) RETURN count(n) as cnt",
                ns=TEST_NAMESPACE
            )
            record = await result.single()
            node_count = record["cnt"] if record else 0

            # 检查该命名空间的关系数
            result = await session.run(
                "MATCH (n {namespace: $ns})-[r]->(m {namespace: $ns}) RETURN count(r) as cnt",
                ns=TEST_NAMESPACE
            )
            record = await result.single()
            rel_count = record["cnt"] if record else 0

            print(f"命名空间 '{TEST_NAMESPACE}':")
            print(f"  节点数: {node_count}")
            print(f"  关系数: {rel_count}")

            if node_count > 0:
                # 展示所有节点
                result = await session.run(
                    "MATCH (n {namespace: $ns}) RETURN labels(n) as labels, n.name as name, n.node_id as node_id LIMIT 20",
                    ns=TEST_NAMESPACE
                )
                records = await result.data()
                print(f"\n  节点详情 (前20个):")
                for r in records:
                    print(f"    [{','.join(r['labels'])}] name={r['name']}, node_id={r['node_id']}")

            if rel_count > 0:
                # 展示所有关系
                result = await session.run(
                    "MATCH (a {namespace: $ns})-[r]->(b {namespace: $ns}) "
                    "RETURN a.name as from_name, type(r) as rel_type, b.name as to_name LIMIT 20",
                    ns=TEST_NAMESPACE
                )
                records = await result.data()
                print(f"\n  关系详情 (前20条):")
                for r in records:
                    print(f"    ({r['from_name']}) -[{r['rel_type']}]-> ({r['to_name']})")

            return node_count, rel_count
    finally:
        await driver.close()


async def write_test_memory():
    """通过 API 写入一条测试记忆"""
    import httpx
    API_BASE = os.getenv("API_BASE", "http://localhost:8000")

    async with httpx.AsyncClient(timeout=30) as client:
        # 登录
        login_resp = await client.post(f"{API_BASE}/api/v1/auth/login", json={
            "username": "admin",
            "password": "admin123"
        })
        if login_resp.status_code != 200:
            print(f"登录失败: {login_resp.status_code} {login_resp.text}")
            return False
        token = login_resp.json().get("access_token", "")

        # 写入
        content = "张伟是华为的高级工程师，他负责5G基站的核心芯片设计，使用了Cadence Virtuoso工具进行电路仿真"
        write_resp = await client.post(
            f"{API_BASE}/api/v1/memory/write",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "content": content,
                "namespace": TEST_NAMESPACE,
                "agent_id": "verify-test"
            }
        )
        if write_resp.status_code != 200:
            print(f"写入失败: {write_resp.status_code} {write_resp.text[:500]}")
            return False

        data = write_resp.json()
        print(f"\n写入成功:")
        print(f"  ID: {data.get('mem_id', 'N/A')}")
        print(f"  路由: {data.get('target_stores', [])}")
        routing = data.get("routing_details", {})
        if routing:
            neo4j_detail = routing.get("neo4j_store", {})
            if neo4j_detail:
                print(f"  Neo4j 详情: {neo4j_detail}")
        return True


async def cleanup_test_data():
    """清理测试数据"""
    driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        async with driver.session(database=NEO4J_DATABASE) as session:
            result = await session.run(
                "MATCH (n {namespace: $ns}) DETACH DELETE n RETURN count(n) as cnt",
                ns=TEST_NAMESPACE
            )
            record = await result.single()
            cnt = record["cnt"] if record else 0
            print(f"\n已清理 {cnt} 个节点及其关系")
    finally:
        await driver.close()


async def main():
    print("=" * 60)
    print("Neo4j 关系修复验证")
    print("=" * 60)

    # 1. 先清理旧测试数据
    print("\n[1] 清理旧测试数据...")
    await cleanup_test_data()

    # 2. 写入测试记忆
    print("\n[2] 写入测试记忆...")
    ok = await write_test_memory()
    if not ok:
        print("写入失败，跳过验证")
        return

    # 3. 等待一下确保写入完成
    print("\n等待 2 秒...")
    await asyncio.sleep(2)

    # 4. 检查 Neo4j
    print("\n[3] 检查 Neo4j 数据...")
    node_count, rel_count = await check_neo4j()

    # 5. 判定结果
    print("\n" + "=" * 60)
    if rel_count > 0:
        print("✅ 验证通过：Neo4j 关系已成功创建！")
    else:
        print("❌ 验证失败：Neo4j 仍无关系数据")
        if node_count > 0:
            print("   节点存在但关系缺失 — 需要进一步排查")
        else:
            print("   连节点都没有 — 检查服务连接")


if __name__ == "__main__":
    asyncio.run(main())
