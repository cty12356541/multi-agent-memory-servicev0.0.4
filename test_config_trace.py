import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

import json
from pathlib import Path

config_dir = Path('d:/公司项目/multi-agent-memory-servicev0.0.4/configs')
auth_file = config_dir / 'auth.json'
with open(auth_file, 'r') as f:
    auth_data = json.load(f)
print('Raw auth.json:', json.dumps(auth_data, indent=2))

from memory_service.core.config import _substitute_env_vars, _load_config_files

# Load all configs like get_config does
data = _load_config_files(str(config_dir))
print('\nLoaded data auth section:', json.dumps(data.get('auth', {}), indent=2))

# Now substitute
substituted = _substitute_env_vars(data)
print('\nSubstituted auth section:', json.dumps(substituted.get('auth', {}), indent=2))

from memory_service.core.config import ServiceConfig
config = ServiceConfig.from_dict(data)
print('\nConfig.auth.jwt_secret after from_dict:', config.auth.jwt_secret)

final_config = config._apply_defaults()
print('Config.auth.jwt_secret after _apply_defaults:', final_config.auth.jwt_secret)
