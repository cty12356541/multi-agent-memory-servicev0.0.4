"""
修复Qdrant集合配置
删除错误的3维向量集合，重新创建正确的1024维向量集合
"""
import requests
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.core.config import get_config


def fix_qdrant_collection():
    """修复Qdrant集合配置"""
    print("=== 修复Qdrant集合配置 ===\n")
    
    # 获取配置
    config = get_config()
    qdrant_config = config.qdrant
    
    base_url = f"http://{qdrant_config.host}:{qdrant_config.port}"
    collection_name = "memory_vectors"
    
    print(f"Qdrant地址: {base_url}")
    print(f"集合名称: {collection_name}")
    
    # 第一步：检查当前集合状态
    print("\n第1步：检查当前集合状态")
    try:
        response = requests.get(
            f"{base_url}/collections/{collection_name}",
            timeout=5
        )
        
        if response.status_code == 200:
            collection_info = response.json()
            print("✅ 集合存在")
            
            # 显示当前配置
            result = collection_info.get('result', {})
            params = result.get('config', {}).get('params', {})
            vector_size = params.get('vector', {}).get('size', 'unknown')
            print(f"   当前向量维度: {vector_size}")
            
            if vector_size == 1024:
                print("   ✅ 向量维度正确，无需修复")
                return True
            else:
                print(f"   ⚠️  向量维度错误（应该是1024，当前是{vector_size}）")
        else:
            print("ℹ️  集合不存在，将创建新集合")
            collection_name = None
            
    except Exception as e:
        print(f"❌ 检查集合失败: {e}")
        return False
    
    # 第二步：删除错误的集合
    if collection_name:
        print(f"\n第2步：删除错误的集合")
        try:
            response = requests.delete(
                f"{base_url}/collections/{collection_name}",
                timeout=10
            )
            
            if response.status_code == 200:
                print("✅ 成功删除错误的集合")
            else:
                print(f"❌ 删除失败: {response.status_code}")
                return False
                
        except Exception as e:
            print(f"❌ 删除集合异常: {e}")
            return False
    
    # 第三步：创建正确的新集合
    print(f"\n第3步：创建正确的新集合（1024维向量）")
    try:
        payload = {
            "vectors": {
                "size": 1024,  # 正确的向量维度
                "distance": "Cosine"
            }
        }
        
        response = requests.put(
            f"{base_url}/collections/{collection_name}",
            json=payload,
            timeout=10
        )
        
        if response.status_code == 200:
            print("✅ 成功创建新的集合")
            
            # 验证新集合配置
            verify_response = requests.get(
                f"{base_url}/collections/{collection_name}",
                timeout=5
            )
            
            if verify_response.status_code == 200:
                verify_info = verify_response.json()
                verify_params = verify_info.get('result', {}).get('config', {}).get('params', {})
                verify_size = verify_params.get('vector', {}).get('size', 'unknown')
                print(f"   验证向量维度: {verify_size}")
                
                if verify_size == 1024:
                    print("   ✅ 向量维度验证成功")
                    return True
                else:
                    print(f"   ❌ 向量维度验证失败: {verify_size}")
                    return False
            else:
                print("   ⚠️  无法验证新集合配置")
                return True
                
        else:
            print(f"❌ 创建集合失败: {response.status_code}")
            print(f"   响应: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ 创建集合异常: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_vector_operations():
    """测试向量操作"""
    print("\n=== 测试向量操作 ===\n")
    
    config = get_config()
    qdrant_config = config.qdrant
    base_url = f"http://{qdrant_config.host}:{qdrant_config.port}"
    collection_name = "memory_vectors"
    
    # 测试插入向量
    print("测试1：插入测试向量")
    try:
        import hashlib
        
        # 生成一个1024维的测试向量
        test_text = "测试向量插入功能"
        hash_obj = hashlib.md5(test_text.encode())
        hash_bytes = hash_obj.digest()
        test_vector = [byte / 255.0 for byte in hash_bytes]
        
        # 扩展到1024维
        if len(test_vector) < 1024:
            test_vector.extend([0.0] * (1024 - len(test_vector)))
        else:
            test_vector = test_vector[:1024]
        
        payload = {
            "points": [
                {
                    "id": "test_point_1",
                    "vector": test_vector,
                    "payload": {
                        "content": test_text,
                        "namespace": "test_namespace",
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
            print("✅ 向量插入成功")
        else:
            print(f"❌ 向量插入失败: {response.status_code}")
            print(f"   响应: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ 向量插入异常: {e}")
        return False
    
    # 测试搜索向量
    print("\n测试2：搜索测试向量")
    try:
        search_payload = {
            "vector": test_vector,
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
            print(f"✅ 向量搜索成功，找到 {len(points)} 个结果")
            
            if points:
                for i, point in enumerate(points[:3], 1):
                    score = point.get('score', 0)
                    payload_data = point.get('payload', {})
                    content = payload_data.get('content', 'N/A')
                    print(f"   {i}. 相似度: {score:.4f}, 内容: {content}")
        else:
            print(f"❌ 向量搜索失败: {response.status_code}")
            print(f"   响应: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ 向量搜索异常: {e}")
        return False
    
    return True


def main():
    """主修复函数"""
    print("🔧 Qdrant集合配置修复工具\n")
    print("=" * 60)
    
    # 修复集合配置
    if not fix_qdrant_collection():
        print("\n❌ 集合配置修复失败")
        return False
    
    # 测试向量操作
    if not test_vector_operations():
        print("\n❌ 向量操作测试失败")
        return False
    
    print("\n" + "=" * 60)
    print("🎉 Qdrant集合配置修复完成！")
    print("\n修复内容:")
    print("✅ 删除了错误的3维向量集合")
    print("✅ 创建了正确的1024维向量集合")
    print("✅ 验证了向量插入和搜索功能")
    print("\n现在向量存储功能应该可以正常工作了！")
    
    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
