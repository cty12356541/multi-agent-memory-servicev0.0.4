import psycopg2

conn = psycopg2.connect(
    host='localhost',
    port=5432,
    database='memory_service',
    user='postgres',
    password='postgres'
)

cursor = conn.cursor()
cursor.execute('''
    SELECT column_name, data_type 
    FROM information_schema.columns 
    WHERE table_name = 'mid_term_logs' 
    ORDER BY ordinal_position
''')

columns = cursor.fetchall()
print('mid_term_logs 表结构:')
for col in columns:
    print(f'  - {col[0]}: {col[1]}')

cursor.close()
conn.close()
