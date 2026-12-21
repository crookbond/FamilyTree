import toolenv  # noqa: F401  must stay first: picks prod (default) or --test database
"""Quick verification of seeded data"""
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
print("DATABASE VERIFICATION")
print("=" * 70)

with driver.session(database=NEO4J_DATABASE) as session:
    # Count total nodes
    result = session.run("MATCH (p:Person) RETURN count(p) as count")
    total_nodes = result.single()['count']

    # Count nodes with emails
    result = session.run("""
        MATCH (p:Person)
        WHERE p.misc IS NOT NULL AND p.misc CONTAINS 'email'
        RETURN count(p) as count
    """)
    nodes_with_email = result.single()['count']

    # Count nodes with phones
    result = session.run("""
        MATCH (p:Person)
        WHERE p.misc IS NOT NULL AND p.misc CONTAINS 'phone'
        RETURN count(p) as count
    """)
    nodes_with_phone = result.single()['count']

    # Count relationships
    result = session.run("""
        MATCH (p:Person)
        WHERE EXISTS { (:Person)-[:PARENT_OF]->(p) }
        RETURN count(p) as count
    """)
    nodes_with_parents = result.single()['count']

    # Find Arun
    result = session.run("""
        MATCH (p:Person {firstName: 'Arun', lastName: 'Mehta'})
        RETURN p.id as id, p.misc as misc, head([(x:Person)-[:PARENT_OF {slot: 1}]->(p) | x.id]) as parent1
    """)
    arun_record = result.single()

    # Sample some nodes with emails
    result = session.run("""
        MATCH (p:Person)
        WHERE p.misc CONTAINS 'email'
        RETURN p.firstName as firstName, p.lastName as lastName, p.misc as misc
        LIMIT 5
    """)
    sample_emails = list(result)

    # Sample some nodes with phones
    result = session.run("""
        MATCH (p:Person)
        WHERE p.misc CONTAINS 'phone'
        RETURN p.firstName as firstName, p.lastName as lastName, p.misc as misc
        LIMIT 5
    """)
    sample_phones = list(result)

    print(f"\n✓ Total person nodes: {total_nodes}")
    print(f"✓ Nodes with email: {nodes_with_email} ({nodes_with_email/total_nodes*100:.1f}%)")
    print(f"✓ Nodes with phone: {nodes_with_phone} ({nodes_with_phone/total_nodes*100:.1f}%)")
    print(f"✓ Nodes with family relationships: {nodes_with_parents}")

    if arun_record:
        print(f"\n✓ Arun Mehta found:")
        print(f"  ID: {arun_record['id']}")
        print(f"  Data: {arun_record['misc']}")
        print(f"  Has parents: {'Yes' if arun_record['parent1'] else 'No'}")

    print(f"\nSample nodes with emails:")
    for record in sample_emails:
        print(f"  {record['firstName']} {record['lastName']}: {record['misc']}")

    print(f"\nSample nodes with phones:")
    for record in sample_phones:
        print(f"  {record['firstName']} {record['lastName']}: {record['misc']}")

driver.close()
print("\n✓ Verification complete - Database ready for frontend testing!")
