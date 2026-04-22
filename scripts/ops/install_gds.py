#!/usr/bin/env python
"""
Neo4j Graph Data Science (GDS) Plugin Installation Script

This script installs or verifies the Neo4j GDS plugin for Neo4j 5.x.

Usage:
    python install_gds.py [--check-only] [--config CONFIG_PATH]

Options:
    --check-only      Dry run mode - only check status without making changes
    --config PATH     Path to databases.json config file (default: configs/databases.json)
"""

import argparse
import json
import logging
import os
import sys
import urllib.request
import subprocess
from pathlib import Path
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


# GDS download URLs for Neo4j 5.x
GDS_DOWNLOAD_URLS = {
    "5.0": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.1": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.2": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.3": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.4": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.5": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.6": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.7": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.8": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.9": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.10": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.11": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.12": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.13": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.14": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.15": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.16": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.17": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.18": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.19": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.20": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.21": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.22": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.23": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.24": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
    "5.25": "https://github.com/neo4j/graph-data-science/releases/download/2.6.0/neo4j-graph-data-science-2.6.0.jar",
}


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


def check_gds_installed(driver) -> bool:
    """Check if GDS plugin is installed."""
    try:
        with driver.session() as session:
            result = session.run("CALL gds.list()")
            # Try to fetch at least one record
            record = result.peek()
            if record is not None:
                logger.info("GDS plugin is installed and available")
                return True
    except Exception as e:
        # GDS procedures not available
        logger.info("GDS plugin not detected: %s", str(e))
    return False


def get_gds_version(driver) -> Optional[str]:
    """Get GDS plugin version."""
    try:
        with driver.session() as session:
            result = session.run("CALL gds.version()")
            record = result.single()
            if record:
                version = record['version']
                logger.info("GDS version: %s", version)
                return version
    except Exception as e:
        logger.error("Failed to query GDS version: %s", e)
    return None


def download_gds_jar(url: str, dest_path: str) -> bool:
    """Download GDS JAR file."""
    try:
        logger.info("Downloading GDS plugin from %s", url)
        urllib.request.urlretrieve(url, dest_path)
        logger.info("Downloaded GDS JAR to %s", dest_path)
        return True
    except Exception as e:
        logger.error("Failed to download GDS JAR: %s", e)
        return False


def find_neo4j_plugins_dir() -> Optional[Path]:
    """Find Neo4j plugins directory."""
    # Try common paths for Docker deployments
    candidates = [
        Path.cwd() / "neo4j-plugins",
        Path.home() / "neo4j-plugins",
        Path("/var/lib/neo4j/plugins"),
        Path("/plugins"),
    ]

    # Also check if running in Docker
    if os.path.exists("/plugins"):
        candidates.insert(0, Path("/plugins"))

    for path in candidates:
        if path.exists() and path.is_dir():
            logger.info("Found plugins directory: %s", path)
            return path

    logger.warning("Could not find Neo4j plugins directory")
    logger.info("Please ensure Neo4j plugins directory is accessible")
    return None


def install_gds(
    driver,
    neo4j_version: str,
    plugins_dir: Optional[Path],
    check_only: bool = False
) -> bool:
    """Install GDS plugin if not already installed."""
    # Check if already installed
    if check_gds_installed(driver):
        logger.info("GDS plugin is already installed")
        version = get_gds_version(driver)
        if version:
            logger.info("Current GDS version: %s", version)
        return True

    if check_only:
        logger.info("CHECK-ONLY MODE: GDS is not installed but no changes will be made")
        logger.info("To install GDS, run this script without --check-only flag")
        return False

    # Find plugins directory
    if not plugins_dir:
        plugins_dir = find_neo4j_plugins_dir()
        if not plugins_dir:
            logger.error("Cannot proceed without plugins directory")
            return False

    # Get download URL for Neo4j version
    version_prefix = neo4j_version.split('.')[0] + '.' + neo4j_version.split('.')[1]
    gds_url = GDS_DOWNLOAD_URLS.get(version_prefix)
    if not gds_url:
        logger.error("No GDS download URL found for Neo4j %s", neo4j_version)
        logger.error("Supported Neo4j versions: %s", ', '.join(GDS_DOWNLOAD_URLS.keys()))
        return False

    # Download GDS JAR
    jar_path = plugins_dir / "neo4j-graph-data-science-2.6.0.jar"
    if jar_path.exists():
        logger.info("GDS JAR already exists at %s", jar_path)
    else:
        if not download_gds_jar(gds_url, str(jar_path)):
            return False

    logger.info("GDS plugin JAR downloaded successfully")
    logger.info("Please restart Neo4j to load the plugin:")
    logger.info("  docker-compose restart neo4j")
    logger.info("  or")
    logger.info("  systemctl restart neo4j")

    return True


def restart_neo4j() -> bool:
    """Restart Neo4j service."""
    try:
        # Try docker-compose first
        result = subprocess.run(
            ["docker-compose", "restart", "neo4j"],
            capture_output=True,
            text=True,
            timeout=60
        )
        if result.returncode == 0:
            logger.info("Neo4j restarted via docker-compose")
            return True

        # Try systemctl
        result = subprocess.run(
            ["systemctl", "restart", "neo4j"],
            capture_output=True,
            text=True,
            timeout=60
        )
        if result.returncode == 0:
            logger.info("Neo4j restarted via systemctl")
            return True

        logger.warning("Could not restart Neo4j automatically")
        logger.info("Please restart Neo4j manually:")
        logger.info("  docker-compose restart neo4j")
        logger.info("  or")
        logger.info("  systemctl restart neo4j")
        return False
    except Exception as e:
        logger.error("Failed to restart Neo4j: %s", e)
        return False


def verify_gds(driver) -> bool:
    """Verify GDS plugin is working."""
    logger.info("Verifying GDS plugin installation...")

    # Check version
    gds_version = get_gds_version(driver)
    if not gds_version:
        logger.error("Could not verify GDS version")
        return False

    # List procedures
    try:
        with driver.session() as session:
            result = session.run("CALL gds.list() YIELD name, signature")
            procedures = list(result)
            logger.info("Available GDS procedures: %d", len(procedures))
            for proc in procedures[:5]:  # Show first 5
                logger.info("  - %s: %s", proc['name'], proc['signature'])
            if len(procedures) > 5:
                logger.info("  ... and %d more", len(procedures) - 5)
    except Exception as e:
        logger.error("Failed to list GDS procedures: %s", e)
        return False

    logger.info("GDS plugin verification PASSED")
    return True


def print_report(
    neo4j_version: Optional[str],
    gds_installed: bool,
    gds_version: Optional[str],
    check_only: bool
):
    """Print installation status report."""
    print("\n" + "=" * 60)
    print("NEO4J GDS PLUGIN STATUS REPORT")
    print("=" * 60)
    print(f"Neo4j Version:  {neo4j_version or 'Unknown'}")
    print(f"GDS Installed:  {'Yes' if gds_installed else 'No'}")
    print(f"GDS Version:    {gds_version or 'N/A'}")
    print(f"Mode:           {'Check Only' if check_only else 'Installation'}")
    print("=" * 60)

    if not gds_installed:
        print("\nGDS plugin is NOT installed")
        if check_only:
            print("Run without --check-only to install GDS")
        else:
            print("Installation steps will be performed")
    else:
        print("\nGDS plugin is installed and ready")
    print("=" * 60 + "\n")


def main():
    parser = argparse.ArgumentParser(
        description='Install or verify Neo4j GDS plugin',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        '--check-only',
        action='store_true',
        help='Dry run mode - only check status without making changes'
    )
    parser.add_argument(
        '--config',
        default='configs/databases.json',
        help='Path to databases.json config file (default: configs/databases.json)'
    )
    args = parser.parse_args()

    logger.info("Neo4j GDS Plugin Installation Script")
    logger.info("Mode: %s", "CHECK-ONLY" if args.check_only else "INSTALLATION")

    # Load config
    config = load_config(args.config)
    config = expand_env_vars(config)

    uri = config['uri']
    user = config['user']
    password = config['password']

    # Get Neo4j driver
    driver = get_neo4j_driver(uri, user, password)

    try:
        # Get Neo4j version
        neo4j_version = get_neo4j_version(driver)
        if not neo4j_version:
            logger.error("Could not determine Neo4j version")
            sys.exit(1)

        # Check GDS status
        gds_installed = check_gds_installed(driver)
        gds_version = get_gds_version(driver) if gds_installed else None

        # Print report
        print_report(neo4j_version, gds_installed, gds_version, args.check_only)

        # Install if needed
        if not gds_installed:
            plugins_dir = find_neo4j_plugins_dir()
            success = install_gds(driver, neo4j_version, plugins_dir, args.check_only)
            if success and not args.check_only:
                logger.info("GDS plugin files downloaded")
                logger.info("To complete installation:")
                logger.info("1. Restart Neo4j: docker-compose restart neo4j")
                logger.info("2. Run this script again to verify")
                logger.info("3. Or run: python verify_gds.py")
            elif not success:
                logger.error("Failed to install GDS plugin")
                sys.exit(1)
        else:
            # Verify existing installation
            if not verify_gds(driver):
                logger.error("GDS verification failed")
                sys.exit(1)

        logger.info("Script completed successfully")
        sys.exit(0)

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
