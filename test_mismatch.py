import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

from memory_service.core.config import get_config
get_config.cache_clear()

# Simulate what happens during pytest conftest import
# First, import the config module which defines _TS1_JWT_SECRET
import ts1.conftest as conftest
print('_TS1_JWT_SECRET from conftest:', conftest._TS1_JWT_SECRET)

# Now simulate what auth_headers fixture does
from memory_service.core.security import create_jwt

token = create_jwt(
    payload={"sub": "test_user_001", "username": "testuser", "email": "test@example.com", "roles": ["user"], "permission": "read_write", "type": "access"},
    secret=conftest._TS1_JWT_SECRET,
    expiration_minutes=60
)
print('Token created with conftest secret:', token[:50] + '...')

# Now check what secret the app's validator would use
c = get_config()
print('App config jwt_secret:', c.auth.jwt_secret)

# Try to decode with app's secret
from memory_service.core.security import decode_jwt
try:
    decoded = decode_jwt(token, c.auth.jwt_secret)
    print('Decode with app secret SUCCESS:', decoded.get('sub'))
except Exception as e:
    print('Decode with app secret FAILED:', str(e))

# Try to decode with conftest secret
try:
    decoded = decode_jwt(token, conftest._TS1_JWT_SECRET)
    print('Decode with conftest secret SUCCESS:', decoded.get('sub'))
except Exception as e:
    print('Decode with conftest secret FAILED:', str(e))
