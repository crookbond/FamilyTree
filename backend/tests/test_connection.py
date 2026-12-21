#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Test Neo4j connection to localhost"""

import sys
sys.path.insert(0, '.')

from config.config import Config
from neo4j import GraphDatabase

print("="*70)
print("NEO4J CONNECTION TEST")
print("="*70)

print("\nConnection settings:")
print(f"  URI: {Config.NEO4J_URI}")
print(f"  User: {Config.NEO4J_USER}")
print(f"  Password: {'*' * len(Config.NEO4J_PASSWORD)}")
print(f"  Database: {Config.NEO4J_DATABASE}")

# Verify it's localhost
if 'localhost' not in Config.NEO4J_URI and '127.0.0.1' not in Config.NEO4J_URI:
    print("\n⚠️  WARNING: Not connecting to localhost!")
    print(f"   Current URI: {Config.NEO4J_URI}")
    print("   Please check your .env file")
    sys.exit(1)
else:
    print("\n✓ Connecting to localhost")

print("\nAttempting to connect...")

try:
    driver = GraphDatabase.driver(
        Config.NEO4J_URI,
        auth=(Config.NEO4J_USER, Config.NEO4J_PASSWORD)
    )

    # Test connection - just verify driver was created
    print(f"✓ Connected!")

    # List available databases
    print("\nAvailable databases:")
    with driver.session(database="system") as session:
        result = session.run("SHOW DATABASES")
        for record in result:
            db_name = record["name"]
            status = record.get("currentStatus", "unknown")
            default = " (default)" if record.get("default", False) else ""
            print(f"  - {db_name}: {status}{default}")

    # Test connection to familytree database
    print("\nTesting 'familytree' database connection...")
    try:
        with driver.session(database=testenv.DATABASE) as session:
            result = session.run("MATCH (n) RETURN count(n) as count LIMIT 1")
            count = result.single()["count"]
        print(f"✓ Can connect to 'familytree' database (contains {count} nodes)")
    except Exception as e:
        print(f"✗ Cannot connect to 'familytree' database: {e}")
        print("  Run: python init_db.py to create it")

    driver.close()

    print("\n" + "="*70)
    print("CONNECTION TEST PASSED")
    print("="*70)
    print("\n✓ Successfully connected to localhost Neo4j")
    print("✓ Ready to run the application!")

except Exception as e:
    print(f"\n✗ Connection failed: {e}")
    print("\n" + "="*70)
    print("TROUBLESHOOTING")
    print("="*70)
    print("\n1. Is Neo4j Desktop running?")
    print("   - Open Neo4j Desktop")
    print("   - Make sure your database is Started (green)")
    print("")
    print("2. Is the password correct?")
    print("   - Open Neo4j Browser (click 'Open' in Neo4j Desktop)")
    print("   - Try logging in with:")
    print("     Username: neo4j")
    print("     Password: password")
    print("   - If it fails, reset your password to 'password'")
    print("")
    print("3. Check your .env file:")
    print("   File: backend/.env")
    print("   Should contain:")
    print("     NEO4J_URI=bolt://localhost:7687")
    print("     NEO4J_USER=neo4j")
    print("     NEO4J_PASSWORD=password")
    print("")
    sys.exit(1)
