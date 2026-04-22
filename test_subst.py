import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

# Verify env is set
print('AUTH_JWT_SECRET env:', os.environ.get('AUTH_JWT_SECRET'))

# Test the substitution function directly
import re

pattern = r'\$\{([^}:]+)(?::([^}]*))?\}'
test_str = "${AUTH_JWT_SECRET:dev-insecure-memory-service-secret}"

def replace_env_var(match):
    env_var = match.group(1)
    default_value = match.group(2) if match.group(2) is not None else ""
    result = os.getenv(env_var, default_value)
    print(f'  Replacing {match.group(0)}: env_var={env_var}, default={default_value}, result={result}')
    return result

result = re.sub(pattern, replace_env_var, test_str)
print('Result:', result)

# Now load config files
import json
from pathlib import Path

config_dir = Path('d:/公司项目/multi-agent-memory-servicev0.0.4/configs')
auth_file = config_dir / 'auth.json'
with open(auth_file, 'r') as f:
    auth_data = json.load(f)
print('\nauth.json content:', json.dumps(auth_data, indent=2))

# Check the raw loaded value
raw_jwt = auth_data.get('jwt_secret')
print(f'\nRaw jwt_secret from JSON: {raw_jwt}')

# Now apply substitution
from memory_service.core.config import _substitute_env_vars
substituted = _substitute_env_vars({'auth': auth_data})
print(f'\nAfter substitution: {substituted["auth"]["jwt_secret"]}')
