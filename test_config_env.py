import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

from memory_service.core.config import get_config, Config
c = get_config()
print('JWT Secret from get_config():', c.auth.jwt_secret)

# Also test Config wrapper
c2 = Config.get_instance()
print('JWT Secret from Config.get_instance():', c2.auth.jwt_secret)
