# IMPORTANT: Set env vars BEFORE importing the module
import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

# Clear any cached config first
from memory_service.core.config import get_config
get_config.cache_clear()

# Now get config
c = get_config()
print('JWT Secret:', c.auth.jwt_secret)

# Test creating and validating JWT
from memory_service.core.security import create_jwt, decode_jwt

token = create_jwt(
    payload={"sub": "test_user", "username": "test"},
    secret=c.auth.jwt_secret,
    expiration_minutes=60
)
print('Token created:', token[:50] + '...')

decoded = decode_jwt(token, c.auth.jwt_secret)
print('Decoded successfully:', decoded.get('sub'))
