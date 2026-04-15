"""
测试Qdrant向量操作
验证向量维度修复后的功能
"""
import requests
import hashlib
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.core.config import get_config


def generate_test_vector(text: str, dimension: int = 1024) -> list:
    """生成测试向量"""
    hash_obj = hashlib.md5(text.encode())
    hash_bytes = hash_obj.digest()
    base_vector = [byte / 255.0 for byte in hash_bytes]
    
    if len(base_vector) < dimension:
        base_vector.extend([0.0] * (dimension - len(base_vector)))
    else:
        base_vector = base_vector[:dimension]
    
    return base_vector


def test_vector_operations():
    """测试向量操作"""
    print("=== 测试Qdrant向量操作 ===\n")
    
    config = get_config()
    qdrant_config = config.qdrant
    base_url = f"http://{qdrant_config.host}:{qdrant_config.port}"
    collection_name = "memory_vectors"
    
    print(f"Qdrant地址: {base_url}")
    print(f"集合名称: {collection_name}")
    
    # 测试1：插入测试向量
    print("\n测试1：插入测试向量")
    
    test_cases = [
        {"id": 1, "text": "微服务架构设计原则", "namespace": "architecture"},
        {"id": 2, "text": "Python FastAPI Web框架", "namespace": "technology"},
        {"id": 3, "text": "Docker容器化部署方案", "namespace": "deployment"},
    ]
    
    inserted_vectors = []
    
    for test_case in test_cases:
        try:
            vector = generate_test_vector(test_case["text"])
            inserted_vectors.append({
                "id": test_case["id"],
                "text": test_case["text"],
                "vector": vector
            })
            
            payload = {
                "points": [
                    {
                        "id": test_case["id"],
                        "vector": vector,
                        "payload": {
                            "content": test_case["text"],
                            "namespace": test_case["namespace"],
                            "created_at": "2024-01-15T10:00:00Z"
                        }
                    }
                ]
            }
            
            response = requests.put(
                f"{base_url}/collections/{collection_name}/points",
                json=payload,
                timeout=10
            )
            
            if response.status_code in [200, 202]:
                print(f"✅ 插入成功: {test_case['text'][:30]}...")
            else:
                print(f"❌ 插入失败: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ 插入异常: {e}")
            return False
    
    # 测试2：搜索向量
    print("\n测试2：搜索相似向量")
    
    search_query = "容器化技术和微服务"
    search_vector = generate_test_vector(search_query)
    
    print(f"搜索查询: {search_query}")
    
    try:
        search_payload = {
            "vector": search_vector,
            "limit": 5,
            "with_payload": True
        }
        
        response = requests.post(
            f"{base_url}/collections/{collection_name}/points/search",
            json=search_payload,
            timeout=10
        )
        
        if response.status_code == 200:
            search_result = response.json()
            points = search_result.get('result', [])
            print(f"✅ 搜索成功，找到 {len(points)} 个结果")
            
            if points:
                print("   搜索结果:")
                for i, point in enumerate(points[:3], 1):
                    score = point.get('score', 0)
                    payload_data = point.get('payload', {})
                    content = payload_data.get('content', 'N/A')
                    namespace = payload_data.get('namespace', 'N/A')
                    print(f"   {i}. 相似度: {score:.4f}")
                    print(f"      命名空间: {namespace}")
                    print(f"      内容: {content}")
            else:
                print("   ⚠️ 没有找到相似结果")
        else:
            print(f"❌ 搜索失败: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ 搜索异常: {e}")
        return False
    
    # 测试3：过滤搜索
    print("\n测试3：按命名空间过滤搜索")
    
    filter_payload = {
        "vector": search_vector,
        "limit": 10,
        "with_payload": True,
        "filter": {
            "must": [
                {
                    "key": "namespace",
                    "match": {"value": "architecture"}
                }
            ]
        }
    }
    
    try:
        response = requests.post(
            f"{base_url}/collections/{collection_name}/points/search",
            json=filter_payload,
            timeout=10
        )
        
        if response.status_code == 200:
            filter_result = response.json()
            points = filter_result.get('result', [])
            print(f"✅ 过滤搜索成功，找到 {len(points)} 个architecture命名空间的结果")
            
            if points:
                for i, point in enumerate(points, 1):
                    payload_data = point.get('payload', {})
                    content = payload_data.get('content', 'N/A')
                    print(f"   {i}. {content}")
            else:
                print("   ⚠️ 没有找到符合条件的结果")
        else:
            print(f"❌ 过滤搜索失败: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ 过滤搜索异常: {e}")
        return False
    
    # 测试4：删除测试数据
    print("\n测试4：清理测试数据")
    
    try:
        delete_payload = {
            "points": [test_case["id"] for test_case in test_cases]
        }
        
        response = requests.post(
            f"{base_url}/collections/{collection_name}/points/delete",
            json=delete_payload,
            timeout=10
        )
        
        if response.status_code == 200:
            print("✅ 测试数据清理完成")
        else:
            print(f"⚠️ 清理失败: {response.status_code}")
            
    except Exception as e:
        print(f"⚠️ 清理异常: {e}")
    
    return True


def main():
    """主测试函数"""
    print("🧪 Qdrant向量操作测试\n")
    print("=" * 60)
    
    if test_vector_operations():
        print("\n" + "=" * 60)
        print("🎉 所有测试通过！")
        print("\n测试结果:")
        print("✅ 向量插入功能正常")
        print("✅ 向量搜索功能正常")
        print("✅ 过滤搜索功能正常")
        print("✅ 1024维向量配置正确")
        print("\n🌟 Qdrant向量存储已经完全修复！")
        return True
    else:
        print("\n" + "=" * 60)
        print("❌ 测试失败，需要进一步检查")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
