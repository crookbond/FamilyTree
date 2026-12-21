import toolenv  # noqa: F401  must stay first: picks prod (default) or --test database
"""
Complete Database Reset Script
Deletes all data and optionally reinitializes schema
"""
import sys
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from neo4j import GraphDatabase

NEO4J_URI = toolenv.NEO4J_URI
NEO4J_USER = toolenv.NEO4J_USER
NEO4J_PASSWORD = toolenv.NEO4J_PASSWORD
NEO4J_DATABASE = toolenv.DATABASE

def connect_neo4j():
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    driver.verify_connectivity()
    return driver

def reset_database(driver, reinitialize_schema=True):
    """Complete database reset"""
    toolenv.confirm_production('DELETE ALL PEOPLE, USERS AND LINKS')

    print("=" * 70)
    print("DATABASE RESET")
    print("=" * 70)
    print()

    with driver.session(database=NEO4J_DATABASE) as session:
        # Step 1: Count current data
        print("Step 1: Checking current database state...")

        result = session.run("MATCH (n:Person) RETURN count(n) as count")
        person_count = result.single()['count']

        result = session.run("MATCH (n:User) RETURN count(n) as count")
        user_count = result.single()['count']

        result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
        relationship_count = result.single()['count']

        print(f"  Current state:")
        print(f"    Person nodes: {person_count}")
        print(f"    User nodes: {user_count}")
        print(f"    Relationships: {relationship_count}")
        print()

        # Step 2: Delete all data
        print("Step 2: Deleting all data...")

        # Delete all nodes and relationships
        session.run("MATCH (n) DETACH DELETE n")
        print("  ✓ All nodes and relationships deleted")
        print()

        # Step 3: Drop constraints and indexes
        print("Step 3: Dropping constraints and indexes...")

        # Drop constraints
        try:
            session.run("DROP CONSTRAINT person_id_unique IF EXISTS")
            session.run("DROP CONSTRAINT user_id_unique IF EXISTS")
            session.run("DROP CONSTRAINT user_email_unique IF EXISTS")
            session.run("DROP CONSTRAINT parent_claim_id_unique IF EXISTS")
            print("  ✓ Constraints dropped")
        except Exception as e:
            print(f"  Note: {e}")

        # Drop indexes
        try:
            session.run("DROP INDEX person_firstName IF EXISTS")
            session.run("DROP INDEX person_lastName IF EXISTS")
            session.run("DROP INDEX person_birthday IF EXISTS")
            session.run("DROP INDEX person_claimedBy IF EXISTS")
            session.run("DROP INDEX person_isPrivate IF EXISTS")
            session.run("DROP INDEX user_email IF EXISTS")
            session.run("DROP INDEX parent_claim_status IF EXISTS")
            session.run("DROP INDEX parent_claim_targetId IF EXISTS")
            print("  ✓ Indexes dropped")
        except Exception as e:
            print(f"  Note: {e}")

        print()

        # Step 4: Verify database is empty
        print("Step 4: Verifying database is clean...")

        result = session.run("MATCH (n) RETURN count(n) as count")
        remaining_nodes = result.single()['count']

        if remaining_nodes == 0:
            print("  ✓ Database is completely empty")
        else:
            print(f"  ⚠ Warning: {remaining_nodes} nodes still exist")
        print()

        # Step 5: Reinitialize schema (optional)
        if reinitialize_schema:
            print("Step 5: Reinitializing schema...")

            # Create constraints
            session.run("""
                CREATE CONSTRAINT person_id_unique IF NOT EXISTS
                FOR (p:Person) REQUIRE p.id IS UNIQUE
            """)
            print("  ✓ Person.id constraint created")

            session.run("""
                CREATE CONSTRAINT user_id_unique IF NOT EXISTS
                FOR (u:User) REQUIRE u.id IS UNIQUE
            """)
            print("  ✓ User.id constraint created")

            session.run("""
                CREATE CONSTRAINT user_email_unique IF NOT EXISTS
                FOR (u:User) REQUIRE u.email IS UNIQUE
            """)
            print("  ✓ User.email constraint created")

            # Create indexes
            session.run("""
                CREATE INDEX person_firstName IF NOT EXISTS
                FOR (p:Person) ON (p.firstName)
            """)
            print("  ✓ Person.firstName index created")

            session.run("""
                CREATE INDEX person_lastName IF NOT EXISTS
                FOR (p:Person) ON (p.lastName)
            """)
            print("  ✓ Person.lastName index created")

            session.run("""
                CREATE INDEX person_birthday IF NOT EXISTS
                FOR (p:Person) ON (p.birthday)
            """)
            print("  ✓ Person.birthday index created")

            session.run("""
                CREATE INDEX person_claimedBy IF NOT EXISTS
                FOR (p:Person) ON (p.claimedBy)
            """)
            print("  ✓ Person.claimedBy index created")

            session.run("""
                CREATE INDEX person_isPrivate IF NOT EXISTS
                FOR (p:Person) ON (p.isPrivate)
            """)
            print("  ✓ Person.isPrivate index created")

            session.run("""
                CREATE INDEX user_email IF NOT EXISTS
                FOR (u:User) ON (u.email)
            """)
            print("  ✓ User.email index created")

            print()
            print("  ✓ Schema reinitialized with constraints and indexes")
        else:
            print("Step 5: Skipping schema reinitialization")

        print()

    print("=" * 70)
    print("DATABASE RESET COMPLETE")
    print("=" * 70)
    print()
    print("✓ All data deleted")
    if reinitialize_schema:
        print("✓ Schema reinitialized")
    print()
    print("Database is ready for fresh data!")

def main():
    print()
    print("⚠️  WARNING: This will DELETE ALL DATA in the database!")
    print()

    # Confirmation
    response = input("Are you sure you want to reset the database? (yes/no): ").strip().lower()

    if response != 'yes':
        print("\n❌ Database reset cancelled.")
        return

    print()
    reinit = input("Reinitialize schema (constraints & indexes)? (yes/no): ").strip().lower()
    reinitialize_schema = (reinit == 'yes')

    print()
    driver = connect_neo4j()
    print("✓ Connected to Neo4j")
    print()

    reset_database(driver, reinitialize_schema)

    driver.close()

if __name__ == "__main__":
    main()
