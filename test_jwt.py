import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'
os.environ['TS1_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

from memory_service.core.config import Config
c = Config.get_instance()
print('JWT Secret:', c.auth.jwt_secret)

from memory_service.core.security import create_jwt, decode_jwt
secret = c.auth.jwt_secret
token = create_jwt(
    payload={"sub": "test_user", "username": "test"},
    secret=secret,
    expiration_minutes=60
)
print('Token created:', token[:50] + '...')

decoded = decode_jwt(token, secret)
print('Decoded:', decoded)
