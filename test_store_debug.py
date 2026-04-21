import sys
sys.path.insert(0, 'src')

from memory_service.stores import get_postgres_log_store

s1 = get_postgres_log_store()
s2 = get_postgres_log_store()
print("Same instance?", s1 is s2)

if s1 is not None:
    print("s1 type:", type(s1).__name__)
    print("s1 has _data:", hasattr(s1, '_data'))
    if hasattr(s1, '_data'):
        print("s1._data keys:", list(s1._data.keys())[:5] if s1._data else "empty")
    if hasattr(s2, '_data'):
        print("s2._data keys:", list(s2._data.keys())[:5] if s2._data else "empty")
else:
    print("s1 is None! get_postgres_log_store returned None")
