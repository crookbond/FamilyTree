#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Clear all Person nodes from database"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService

print("=" * 70)
print("CLEARING ALL PERSON NODES")
print("=" * 70)

service = Neo4jService()

try:
    # Get count before deletion
    with service.driver.session(database=service.database) as session:
        result = session.run("MATCH (p:Person) RETURN count(p) as count")
        count_before = result.single()['count']
        print(f"\nPerson nodes before deletion: {count_before}")
        
        # Delete all Person nodes
        print("\nDeleting all Person nodes...")
        session.run("MATCH (p:Person) DETACH DELETE p")
        
        # Get count after deletion
        result = session.run("MATCH (p:Person) RETURN count(p) as count")
        count_after = result.single()['count']
        print(f"Person nodes after deletion: {count_after}")
        
    print("\n" + "=" * 70)
    print("DELETION COMPLETE")
    print("=" * 70)
    print(f"\n[OK] Deleted {count_before} Person nodes")
    
except Exception as e:
    print(f"\n[ERROR] Failed to clear database: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
