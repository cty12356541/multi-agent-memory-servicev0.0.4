import psycopg2
import sys
import os
from pathlib import Path

def init_database():
    """初始化 PostgreSQL 数据库表结构"""
    repo = Path(__file__).resolve().parents[2]
    os.chdir(repo)

    connection = psycopg2.connect(
        host="localhost",
        port=5432,
        database="memory_service",
        user="postgres",
        password="postgres"
    )
    
    cursor = connection.cursor()
    
    try:
        print("🔧 开始初始化 PostgreSQL 数据库...")
        
        migrations_dir = "migrations/postgres"
        sql_files = [
            "001_mid_term_logs.sql",
            "002_long_term_relational.sql"
        ]
        
        for sql_file in sql_files:
            file_path = os.path.join(migrations_dir, sql_file)
            if not os.path.exists(file_path):
                print(f"❌ 文件不存在: {file_path}")
                continue
            
            print(f"📄 执行迁移文件: {sql_file}")
            
            with open(file_path, 'r', encoding='utf-8') as f:
                sql = f.read()
            
            cursor.execute(sql)
            connection.commit()
            print(f"✅ 完成: {sql_file}")
        
        print("\n🎉 数据库初始化完成！")
        
        cursor.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            ORDER BY table_name;
        """)
        
        tables = cursor.fetchall()
        print(f"\n📊 创建的表:")
        for table in tables:
            print(f"   - {table[0]}")
            
    except Exception as e:
        connection.rollback()
        print(f"❌ 数据库初始化失败: {e}")
        return False
    finally:
        cursor.close()
        connection.close()
    
    return True

if __name__ == "__main__":
    if init_database():
        sys.exit(0)
    else:
        sys.exit(1)
