import requests

try:
    response = requests.get('http://localhost:6333/')
    print('✅ Qdrant HTTP 连接成功')
    print(f'   状态码: {response.status_code}')
    data = response.json()
    print(f'   版本: {data.get("version", "unknown")}')
    print(f'   服务: {data.get("title", "unknown")}')
except Exception as e:
    print(f'❌ Qdrant 连接失败: {e}')
