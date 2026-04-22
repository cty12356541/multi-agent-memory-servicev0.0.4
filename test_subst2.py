import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

import json
from pathlib import Path

config_dir = Path('d:/公司项目/multi-agent-memory-servicev0.0.4/configs')
auth_file = config_dir / 'auth.json'
with open(auth_file, 'r') as f:
    auth_data = json.load(f)

print('auth_data type:', type(auth_data))
print('auth_data:', auth_data)

from memory_service.core.config import _substitute_env_vars
substituted = _substitute_env_vars({'auth': auth_data})
print('\nsubstituted:', substituted)
print('substituted["auth"]:', substituted.get('auth'))
if substituted.get('auth'):
    print('substituted["auth"] keys:', list(substituted['auth'].keys()))
    print('jwt_secret in substituted["auth"]:', 'jwt_secret' in substituted['auth'])
