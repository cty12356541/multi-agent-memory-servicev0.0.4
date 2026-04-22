"""
Install GDS into the running ts1-neo4j Docker container.
"""
import subprocess
import sys
import time

def run_cmd(cmd, desc=""):
    print(f"\n>>> {desc or cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.returncode != 0 and result.stderr.strip():
        print(f"STDERR: {result.stderr.strip()}")
    return result

# Step 1: Check Neo4j version inside container
r = run_cmd('docker exec ts1-neo4j neo4j --version', "Check Neo4j version in container")

# Step 2: Check if GDS plugin exists
r = run_cmd('docker exec ts1-neo4j ls -la /plugins/', "Check plugins directory")

# Step 3: Check Neo4j config for plugin allowlisting
r = run_cmd('docker exec ts1-neo4j cat /conf/neo4j.conf 2>/dev/null || echo "no conf file"', "Check Neo4j config")

# Step 4: Check environment variables
r = run_cmd('docker exec ts1-neo4j env | findstr /i "gds plugin apoc"', "Check GDS env vars")

# Step 5: Download GDS jar into the container
GDS_URL = "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar"
r = run_cmd(f'docker exec ts1-neo4j bash -c "wget -q -O /plugins/neo4j-graph-data-science-2.6.0.jar {GDS_URL} 2>&1 || curl -sL -o /plugins/neo4j-graph-data-science-2.6.0.jar {GDS_URL} 2>&1"', "Download GDS JAR into container")

# Step 6: Verify file downloaded
r = run_cmd('docker exec ts1-neo4j ls -la /plugins/', "Verify GDS JAR downloaded")

# Step 7: Restart Neo4j to load plugin
r = run_cmd('docker restart ts1-neo4j', "Restart Neo4j container")
print("Waiting 20s for Neo4j to start...")
time.sleep(20)

# Step 8: Test GDS
print("\n--- Testing GDS ---")
r = run_cmd('python -c "from neo4j import GraphDatabase; d=GraphDatabase.driver(\'bolt://localhost:7688\', auth=(\'neo4j\',\'testpassword\')); s=d.session(); r=s.run(\'RETURN gds.version() AS v\'); print(\'GDS version:\', r.single()[0]); s.close(); d.close()"', "Test GDS availability")
if r.returncode != 0:
    print("GDS not yet available - may need manual restart or additional config")
else:
    print("GDS INSTALLED SUCCESSFULLY!")
