import os
os.environ['AUTH_JWT_SECRET'] = 'dev-insecure-memory-service-secret'

from memory_service.core.config import get_config, ServiceConfig, _load_config_files, _substitute_env_vars
get_config.cache_clear()

configs_dir = 'd:/公司项目/multi-agent-memory-servicev0.0.4/configs'
data = _load_config_files(configs_dir)
print('After _load_config_files:')
print('  auth.jwt_secret =', data.get('auth', {}).get('jwt_secret'))

print('\nNow calling _substitute_env_vars...')
data2 = _substitute_env_vars(data)
print('After _substitute_env_vars:')
print('  auth.jwt_secret =', data2.get('auth', {}).get('jwt_secret'))

print('\nNow creating ServiceConfig.from_dict...')
config = ServiceConfig.from_dict(data2)
print('ServiceConfig.auth.jwt_secret =', config.auth.jwt_secret)

print('\nNow calling _apply_defaults...')
final = config._apply_defaults()
print('After _apply_defaults:')
print('  final.auth.jwt_secret =', final.auth.jwt_secret)
