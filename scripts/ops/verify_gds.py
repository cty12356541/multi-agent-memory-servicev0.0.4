#!/usr/bin/env python
"""
Neo4j Graph Data Science (GDS) Plugin Verification Script

This script verifies that the Neo4j GDS plugin is properly installed and accessible.

Usage:
    python verify_gds.py [--config CONFIG_PATH]

Exit Codes:
    0 - GDS plugin is available and working
    1 - GDS plugin is not available or verification failed

Options:
    --config PATH     Path to databases.json config file (default: configs/databases.json)
"""

import argparse
import json
import logging
import os
import sys
from typing import Optional, Dict, Any

try:
    from neo4j import GraphDatabase
except ImportError:
    logging.error("neo4j Python driver not installed. Please install it first:")
    logging.error("pip install neo4j")
    sys.exit(1)


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def load_config(config_path: str) -> Dict[str, Any]:
    """Load Neo4j connection config from databases.json."""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)

        neo4j_config = config['stores']['long_term_graph']
        logger.info("Loaded Neo4j config from %s", config_path)
        return neo4j_config
    except (KeyError, FileNotFoundError, json.JSONDecodeError) as e:
        logger.error("Failed to load config from %s: %s", config_path, e)
        sys.exit(1)


def expand_env_vars(config: Dict[str, Any]) -> Dict[str, Any]:
    """Expand environment variables in config values."""
    expanded = {}
    for key, value in config.items():
        if isinstance(value, str) and value.startswith('${') and value.endswith('}'):
            env_var = value[2:-1]
            default = None
            if ':' in env_var:
                env_var, default = env_var.split(':', 1)
            expanded[key] = os.getenv(env_var, default)
        else:
            expanded[key] = value
    return expanded


def get_neo4j_driver(uri: str, user: str, password: str):
    """Create and return a Neo4j driver instance."""
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        return driver
    except Exception as e:
        logger.error("Failed to create Neo4j driver: %s", e)
        sys.exit(1)


def verify_neo4j_connection(driver) -> bool:
    """Verify Neo4j connection."""
    try:
        driver.verify_connectivity()
        logger.info("Neo4j connection verified")
        return True
    except Exception as e:
        logger.error("Neo4j connection failed: %s", e)
        return False


def get_neo4j_version(driver) -> Optional[str]:
    """Query Neo4j version."""
    try:
        with driver.session() as session:
            result = session.run("CALL dbms.components() YIELD name, versions, edition")
            record = result.single()
            if record:
                version = record['versions'][0]
                edition = record['edition']
                logger.info("Neo4j %s (%s) detected", version, edition)
                return version
    except Exception as e:
        logger.error("Failed to query Neo4j version: %s", e)
    return None


def verify_gds_list(driver) -> bool:
    """Verify GDS list() procedure is available."""
    try:
        with driver.session() as session:
            result = session.run("CALL gds.list()")
            records = list(result)
            logger.info("GDS list() returned %d procedures", len(records))
            if records:
                logger.info("Available GDS procedures (first 5):")
                for i, record in enumerate(records[:5]):
                    logger.info("  %d. %s - %s", i+1, record.get('name'), record.get('signature'))
                if len(records) > 5:
                    logger.info("  ... and %d more", len(records) - 5)
                return True
            logger.warning("GDS list() returned empty result")
            return False
    except Exception as e:
        logger.error("GDS list() failed: %s", e)
        return False


def verify_gds_version(driver) -> Optional[str]:
    """Verify GDS version."""
    try:
        with driver.session() as session:
            result = session.run("CALL gds.version()")
            record = result.single()
            if record:
                version = record.get('version')
                logger.info("GDS version: %s", version)
                return version
    except Exception as e:
        logger.error("GDS version() failed: %s", e)
    return None


def verify_gds_projection(driver) -> bool:
    """Verify GDS graph projection (basic test)."""
    try:
        with driver.session() as session:
            # Check if we can list existing graphs
            result = session.run("CALL gds.graph.list()")
            records = list(result)
            logger.info("GDS graph.list() found %d graphs", len(records))
            return True
    except Exception as e:
        logger.error("GDS graph.list() failed: %s", e)
        return False


def print_verification_report(
    neo4j_connected: bool,
    neo4j_version: Optional[str],
    gds_available: bool,
    gds_version: Optional[str],
    gds_list_ok: bool,
    gds_projection_ok: bool
):
    """Print verification report."""
    print("\n" + "=" * 70)
    print("NEO4J GDS VERIFICATION REPORT")
    print("=" * 70)

    # Neo4j connection
    neo4j_status = "✓ PASS" if neo4j_connected else "✗ FAIL"
    print(f"Neo4j Connection:  {neo4j_status}")
    if neo4j_version:
        print(f"Neo4j Version:     {neo4j_version}")
    else:
        print(f"Neo4j Version:     Unknown")

    # GDS plugin
    gds_status = "✓ PASS" if gds_available else "✗ FAIL"
    print(f"GDS Available:     {gds_status}")
    if gds_version:
        print(f"GDS Version:       {gds_version}")
    else:
        print(f"GDS Version:       Unknown")

    # GDS procedures
    gds_list_status = "✓ PASS" if gds_list_ok else "✗ FAIL"
    print(f"GDS Procedures:    {gds_list_status}")

    # GDS graph projection
    gds_proj_status = "✓ PASS" if gds_projection_ok else "✗ FAIL"
    print(f"GDS Projection:    {gds_proj_status}")

    print("=" * 70)

    # Overall result
    all_passed = all([
        neo4j_connected,
        gds_available,
        gds_list_ok,
        gds_projection_ok
    ])

    if all_passed:
        print("\n✓ ALL CHECKS PASSED - GDS plugin is properly installed and working")
    else:
        print("\n✗ VERIFICATION FAILED - Some checks did not pass")
        print("\nTroubleshooting:")
        if not neo4j_connected:
            print("  - Check Neo4j is running and accessible")
        if not gds_available:
            print("  - GDS plugin may not be installed")
            print("  - Run: python install_gds.py")
            print("  - Restart Neo4j after installation")
        if not gds_list_ok:
            print("  - GDS procedures may not be properly loaded")
            print("  - Check neo4j.conf: dbms.security.procedures.unrestricted=gds.*")
        if not gds_projection_ok:
            print("  - GDS graph projection may require additional setup")

    print("=" * 70 + "\n")

    return all_passed


def main():
    parser = argparse.ArgumentParser(
        description='Verify Neo4j GDS plugin installation',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        '--config',
        default='configs/databases.json',
        help='Path to databases.json config file (default: configs/databases.json)'
    )
    args = parser.parse_args()

    logger.info("Neo4j GDS Plugin Verification Script")

    # Load config
    config = load_config(args.config)
    config = expand_env_vars(config)

    uri = config['uri']
    user = config['user']
    password = config['password']

    # Get Neo4j driver
    driver = get_neo4j_driver(uri, user, password)

    try:
        # Verify Neo4j connection
        neo4j_connected = verify_neo4j_connection(driver)
        if not neo4j_connected:
            logger.error("Cannot proceed without Neo4j connection")
            sys.exit(1)

        # Get Neo4j version
        neo4j_version = get_neo4j_version(driver)

        # Verify GDS list()
        gds_list_ok = verify_gds_list(driver)
        gds_available = gds_list_ok

        # Get GDS version
        gds_version = verify_gds_version(driver) if gds_available else None

        # Verify GDS graph projection
        gds_projection_ok = verify_gds_projection(driver) if gds_available else False

        # Print report
        all_passed = print_verification_report(
            neo4j_connected,
            neo4j_version,
            gds_available,
            gds_version,
            gds_list_ok,
            gds_projection_ok
        )

        if all_passed:
            sys.exit(0)
        else:
            sys.exit(1)

    except KeyboardInterrupt:
        logger.info("Script interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error("Unexpected error: %s", e)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        driver.close()


if __name__ == '__main__':
    main()
