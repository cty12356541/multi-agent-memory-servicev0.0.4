import httpx, asyncio

async def t():
    r = await httpx.AsyncClient(timeout=30).get('http://127.0.0.1:8000/health')
    print(r.status_code, r.text[:200])

asyncio.run(t())
