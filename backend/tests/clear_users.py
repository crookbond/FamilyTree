#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Clear all users from the database
This will remove all User nodes but keep Person nodes intact
"""

from services.neo4j_service import Neo4jService
from config.config import Config
import sys

def clear_users():
    """Delete all User nodes from the database"""
    try:
        service = Neo4jService()

        print("Connecting to Neo4j...")
        print(f"URI: {Config.NEO4J_URI}")
        print(f"Database: familytree")
        print()

        with service.driver.session(database=service.database) as session:
            # Count users before deletion
            count_result = session.run('MATCH (u:User) RETURN count(u) as count')
            before_count = count_result.single()['count']
            print(f"Users in database: {before_count}")

            if before_count == 0:
                print("✓ Database is already empty")
                return

            # Delete all User nodes (DETACH DELETE removes all relationships)
            print("\nDeleting all users...")
            session.run('MATCH (u:User) DETACH DELETE u')

            # Also remove claimedBy references from Person nodes
            print("Clearing claimedBy references from Person nodes...")
            session.run('MATCH (p:Person) WHERE p.claimedBy IS NOT NULL REMOVE p.claimedBy')

            # Count users after deletion
            count_result = session.run('MATCH (u:User) RETURN count(u) as count')
            after_count = count_result.single()['count']

            print(f"\n✓ All users deleted successfully")
            print(f"Users remaining: {after_count}")
            print(f"Person nodes remain intact (claimedBy cleared)")

    except Exception as e:
        print(f"✗ Error: {e}")
        print("\nMake sure:")
        print("  1. Neo4j is running")
        print("  2. Connection settings in backend/.env are correct")
        sys.exit(1)

if __name__ == "__main__":
    print("=" * 60)
    print("CLEAR ALL USERS FROM DATABASE")
    print("=" * 60)
    print()

    confirm = input("This will delete ALL users. Continue? (yes/no): ")
    if confirm.lower() != 'yes':
        print("Cancelled.")
        sys.exit(0)

    print()
    clear_users()
    print()
    print("=" * 60)
