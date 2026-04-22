"""
Install GDS into ts1-neo4j container with proper directory setup.
"""
import subprocess
import time

def run_cmd(cmd, desc=""):
    print(f"\n>>> {desc or cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.returncode != 0 and result.stderr.strip():
        print(f"STDERR: {result.stderr.strip()}")
    return result

# Step 1: Create plugins directory
r = run_cmd('docker exec ts1-neo4j mkdir -p /plugins', "Create /plugins dir")

# Step 2: Check the actual Neo4j home and plugins config
r = run_cmd('docker exec ts1-neo4j bash -c "echo NEO4J_HOME=$NEO4J_HOME && ls /var/lib/neo4j/plugins/ 2>/dev/null || echo no-var-plugins && ls /data/../plugins/ 2>/dev/null || echo no-data-plugins"', "Check Neo4j paths")

# Step 3: Download GDS using wget (available in neo4j docker image)
GDS_JAR = "neo4j-graph-data-science-2.6.0.jar"
GDS_URL = f"https://github.com/neo4j/graph-data-science/releases/download/2.6.0/{GDS_JAR}"
r = run_cmd(f'docker exec ts1-neo4j wget -q -O /plugins/{GDS_JAR} {GDS_URL}', f"Download GDS JAR to /plugins/{GDS_JAR}")
if r.returncode != 0:
    print("wget failed, trying different path...")
    r = run_cmd(f'docker exec ts1-neo4j wget -q -O /var/lib/neo4j/plugins/{GDS_JAR} {GDS_URL}', f"Try /var/lib/neo4j/plugins/")

# Step 4: Verify
r = run_cmd('docker exec ts1-neo4j ls -la /plugins/', "Verify /plugins/")

# Step 5: Set proper env for GDS in docker-compose or container
# Neo4j 5.x needs NEO4J_dbms_security_procedures_unrestricted=gds.*,apoc.*
# And server.directories.plugins=/plugins
# Check current settings
r = run_cmd('docker exec ts1-neo4j bash -c "cat /etc/neo4j/neo4j.conf 2>/dev/null | head -50"', "Check neo4j.conf")

# Step 6: Add config and restart
r = run_cmd('docker exec ts1-neo4j bash -c "echo \'server.directories.plugins=/plugins\' >> /etc/neo4j/neo4j.conf && echo \'dbms.security.procedures.unrestricted=gds.*,apoc.*\' >> /etc/neo4j/neo4j.conf"', "Add GDS config to neo4j.conf")

r = run_cmd('docker restart ts1-neo4j', "Restart Neo4j")
print("Waiting 25s for Neo4j to start with GDS...")
time.sleep(25)

# Step 7: Test
print("\n--- Testing GDS ---")
r = run_cmd('python -c "from neo4j import GraphDatabase; d=GraphDatabase.driver(\'bolt://localhost:7688\', auth=(\'neo4j\',\'testpassword\')); s=d.session(); r=s.run(\'RETURN gds.version() AS v\'); print(\'GDS version:\', r.single()[0]); s.close(); d.close()"', "Test GDS")
print(f"Result: {'GDS OK!' if r.returncode == 0 else 'GDS not available yet'}")
