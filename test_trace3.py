import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

print('=== Step 1: Check env var ===')
print('AUTH_JWT_SECRET =', os.environ.get('AUTH_JWT_SECRET'))

from memory_service.core.config import _load_config_files, _substitute_env_vars, _load_env_file
from pathlib import Path

configs_dir = Path('d:/公司项目/multi-agent-memory-servicev0.0.4/configs')

print('\n=== Step 2: Load .env file ===')
env_vars = _load_env_file(configs_dir / '.env')
print('Loaded from .env:', env_vars)
print('AUTH_JWT_SECRET in .env:', env_vars.get('AUTH_JWT_SECRET'))

print('\n=== Step 3: Check if .env exists ===')
env_file = configs_dir / '.env'
print('.env exists:', env_file.exists())
if env_file.exists():
    with open(env_file, 'r') as f:
        print('.env content:', f.read())

print('\n=== Step 4: Load config files ===')
data = _load_config_files(str(configs_dir))
print('auth.jwt_secret from config file:', data.get('auth', {}).get('jwt_secret'))

print('\n=== Step 5: Manual substitution test ===')
test_dict = {'auth': {'jwt_secret': '${AUTH_JWT_SECRET:dev-insecure-memory-service-secret}'}}
result = _substitute_env_vars(test_dict)
print('Manual substitution result:', result.get('auth', {}).get('jwt_secret'))
