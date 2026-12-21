import toolenv  # noqa: F401  must stay first: picks prod (default) or --test database
"""Quick database status check"""
import sys
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from neo4j import GraphDatabase

NEO4J_URI = toolenv.NEO4J_URI
NEO4J_USER = toolenv.NEO4J_USER
NEO4J_PASSWORD = toolenv.NEO4J_PASSWORD
NEO4J_DATABASE = toolenv.DATABASE

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

print("=" * 70)
print("DATABASE STATUS")
print("=" * 70)

with driver.session(database=NEO4J_DATABASE) as session:
    # Count nodes
    result = session.run("MATCH (n:Person) RETURN count(n) as count")
    person_count = result.single()['count']

    result = session.run("MATCH (n:User) RETURN count(n) as count")
    user_count = result.single()['count']

    result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
    relationship_count = result.single()['count']

    result = session.run("MATCH (n) RETURN count(n) as total")
    total_count = result.single()['total']

    # Check constraints
    result = session.run("SHOW CONSTRAINTS")
    constraints = list(result)

    # Check indexes
    result = session.run("SHOW INDEXES")
    indexes = list(result)

    print(f"\nNodes:")
    print(f"  Person nodes: {person_count}")
    print(f"  User nodes: {user_count}")
    print(f"  Total nodes: {total_count}")

    print(f"\nRelationships:")
    print(f"  Total relationships: {relationship_count}")

    print(f"\nSchema:")
    print(f"  Constraints: {len(constraints)}")
    print(f"  Indexes: {len(indexes)}")

    if total_count == 0:
        print("\n✅ Database is EMPTY and ready for fresh data!")
    else:
        print(f"\n⚠️  Database contains {total_count} nodes")

driver.close()
print("\n" + "=" * 70)
