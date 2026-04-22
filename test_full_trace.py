import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

from memory_service.core.config import get_config, ServiceConfig
get_config.cache_clear()

# Now get_config
config = get_config()
print('After get_config() call:')
print('  config.auth.jwt_secret:', config.auth.jwt_secret)

# Now try using this secret to decode a token
from memory_service.core.security import create_jwt, decode_jwt

secret = config.auth.jwt_secret
print('\nSecret being used:', secret)

token = create_jwt(
    payload={"sub": "test_user_001", "username": "testuser", "permission": "read_write", "type": "access"},
    secret=secret,
    expiration_minutes=60
)
print('Token created:', token[:50] + '...')

try:
    decoded = decode_jwt(token, secret)
    print('Decode SUCCESS:', decoded.get('sub'))
except Exception as e:
    print('Decode FAILED:', str(e))

# Now check what conftest sees
import ts1.conftest as conftest
print('\n_TS1_JWT_SECRET from conftest:', conftest._TS1_JWT_SECRET)

# Create token with conftest secret
conftest_secret = conftest._TS1_JWT_SECRET
token2 = create_jwt(
    payload={"sub": "test_user_001", "username": "testuser", "permission": "read_write", "type": "access"},
    secret=conftest_secret,
    expiration_minutes=60
)

# Try to decode with app's secret
try:
    decoded = decode_jwt(token2, secret)
    print('Token2 decoded with app secret: SUCCESS')
except Exception as e:
    print('Token2 decoded with app secret: FAILED -', str(e))

# Try to decode with conftest's secret
try:
    decoded = decode_jwt(token2, conftest_secret)
    print('Token2 decoded with conftest secret: SUCCESS')
except Exception as e:
    print('Token2 decoded with conftest secret: FAILED -', str(e))
