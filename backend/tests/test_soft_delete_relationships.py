import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Test soft delete (hide) relationships functionality
"""
import sys
import os

# Add UTF-8 encoding support for Windows console
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests
from neo4j import GraphDatabase
from datetime import datetime

# Test configuration
BASE_URL = testenv.SERVER_URL
NEO4J_URI = testenv.NEO4J_URI
NEO4J_USER = testenv.NEO4J_USER
NEO4J_PASSWORD = testenv.NEO4J_PASSWORD

def connect_neo4j():
    """Connect to Neo4j database"""
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        driver.verify_connectivity()
        return driver
    except Exception as e:
        print(f"✗ Failed to connect to Neo4j: {e}")
        sys.exit(1)

def cleanup_test_data(driver):
    """Clean up any existing test data"""
    with driver.session(database=testenv.DATABASE) as session:
        # Delete test users
        session.run("""
            MATCH (u:User)
            WHERE u.email IN ['softdelete1@test.com', 'softdelete2@test.com']
            DETACH DELETE u
        """)
        # Delete test persons
        session.run("""
            MATCH (p:Person)
            WHERE p.firstName IN ['SoftDeleteChild', 'SoftDeleteParent1', 'SoftDeleteParent2']
            DETACH DELETE p
        """)
        # Delete hidden relationships
        session.run("""
            MATCH (h:HiddenRelationship)
            WHERE h.userId IN ['test-user-id']
            DELETE h
        """)

def print_section(title):
    """Print a formatted section header"""
    print("\n" + "-" * 70)
    print(title)
    print("-" * 70)

def main():
    print("=" * 70)
    print("SOFT DELETE RELATIONSHIPS TEST")
    print("=" * 70)

    # Connect to Neo4j
    driver = connect_neo4j()
    print("✓ Connected to Neo4j")

    # Cleanup any existing test data
    cleanup_test_data(driver)
    print("✓ Cleaned up test data")

    try:
        # ===================================================================
        # STEP 1: Create test user and family structure
        # ===================================================================
        print_section("STEP 1: Creating test user and family structure")

        user_data = {
            'email': 'softdelete1@test.com',
            'password': 'password123',
            'firstName': 'SoftDeleteChild',
            'lastName': 'TestUser',
            'birthday': '2000-01-01'
        }

        response = requests.post(f"{BASE_URL}/api/auth/register", json=user_data)
        assert response.status_code == 201, f"User registration failed: {response.text}"
        user = response.json()
        child_person_id = user['person']['id']
        user_id = user['id']
        print(f"✓ User created: {user['firstName']} {user['lastName']}")
        print(f"  User ID: {user_id}")
        print(f"  Person ID: {child_person_id}")

        # Create parent 1
        parent1_data = {
            'firstName': 'SoftDeleteParent1',
            'lastName': 'TestUser',
            'birthday': '1970-01-01',
            'userId': user_id
        }
        response = requests.post(f"{BASE_URL}/api/persons", json=parent1_data)
        assert response.status_code == 201, f"Parent 1 creation failed: {response.text}"
        parent1 = response.json()
        parent1_id = parent1['id']
        print(f"✓ Parent 1 created: {parent1['firstName']} {parent1['lastName']}")

        # Create parent 2
        parent2_data = {
            'firstName': 'SoftDeleteParent2',
            'lastName': 'TestUser',
            'birthday': '1971-01-01',
            'userId': user_id
        }
        response = requests.post(f"{BASE_URL}/api/persons", json=parent2_data)
        assert response.status_code == 201, f"Parent 2 creation failed: {response.text}"
        parent2 = response.json()
        parent2_id = parent2['id']
        print(f"✓ Parent 2 created: {parent2['firstName']} {parent2['lastName']}")

        # Create child
        child_data = {
            'firstName': 'SoftDeleteChild2',
            'lastName': 'TestUser',
            'birthday': '2005-01-01',
            'userId': user_id
        }
        response = requests.post(f"{BASE_URL}/api/persons", json=child_data)
        assert response.status_code == 201, f"Child creation failed: {response.text}"
        child = response.json()
        child_id = child['id']
        print(f"✓ Child created: {child['firstName']} {child['lastName']}")

        # ===================================================================
        # STEP 2: Create parent-child relationships
        # ===================================================================
        print_section("STEP 2: Creating parent-child relationships")

        # Link both parents and the child through the API (links are graph edges)
        response = requests.put(f"{BASE_URL}/api/persons/{child_person_id}", json={
            'userId': user_id, 'parent1': parent1_id, 'parent2': parent2_id, 'children': [child_id]})
        assert response.status_code == 200, f"Linking failed: {response.text}"
        print(f"✓ Linked Parent 1 (slot 1), Parent 2 (slot 2) and Child to Child Person")

        # ===================================================================
        # STEP 3: Verify relationships are visible
        # ===================================================================
        print_section("STEP 3: Verifying relationships are visible")

        # Get parents
        response = requests.get(
            f"{BASE_URL}/api/persons/{child_person_id}/parents",
            params={'userId': user_id}
        )
        assert response.status_code == 200, f"Get parents failed: {response.text}"
        parents = response.json()
        assert parents['parent1'] == parent1_id, "Parent 1 should be visible"
        assert parents['parent2'] == parent2_id, "Parent 2 should be visible"
        print(f"✓ Both parents are visible")

        # Get children
        response = requests.get(
            f"{BASE_URL}/api/persons/{child_person_id}/children",
            params={'userId': user_id}
        )
        assert response.status_code == 200, f"Get children failed: {response.text}"
        children = response.json()
        assert child_id in children['children'], "Child should be visible"
        print(f"✓ Child is visible")

        # ===================================================================
        # STEP 4: Hide parent 1 (soft delete)
        # ===================================================================
        print_section("STEP 4: Hiding parent 1 (soft delete)")

        response = requests.post(
            f"{BASE_URL}/api/persons/{child_person_id}/disconnect-parent",
            json={'userId': user_id, 'parentSlot': 1}
        )
        assert response.status_code == 200, f"Hide parent failed: {response.text}"
        print(f"✓ Parent 1 hidden from user's view")

        # Verify parent 1 is hidden from API
        response = requests.get(
            f"{BASE_URL}/api/persons/{child_person_id}/parents",
            params={'userId': user_id}
        )
        assert response.status_code == 200, f"Get parents failed: {response.text}"
        parents = response.json()
        assert parents['parent1'] is None, "Parent 1 should be hidden"
        assert parents['parent2'] == parent2_id, "Parent 2 should still be visible"
        print(f"✓ Parent 1 is hidden from API response")

        # Verify parent 1 still exists in database
        with driver.session(database=testenv.DATABASE) as session:
            result = session.run("""
                MATCH (p:Person)-[:PARENT_OF {slot: 1}]->(child:Person {id: $child_id})
                RETURN p.id as parent1
            """, child_id=child_person_id)
            record = result.single()
            assert record['parent1'] == parent1_id, "Parent 1 should still exist in DB"
            print(f"✓ Parent 1 still exists in database (soft delete)")

        # ===================================================================
        # STEP 5: Hide child (soft delete)
        # ===================================================================
        print_section("STEP 5: Hiding child (soft delete)")

        response = requests.post(
            f"{BASE_URL}/api/persons/{child_person_id}/disconnect-child/{child_id}",
            json={'userId': user_id}
        )
        assert response.status_code == 200, f"Hide child failed: {response.text}"
        print(f"✓ Child hidden from user's view")

        # Verify child is hidden from API
        response = requests.get(
            f"{BASE_URL}/api/persons/{child_person_id}/children",
            params={'userId': user_id}
        )
        assert response.status_code == 200, f"Get children failed: {response.text}"
        children = response.json()
        assert child_id not in children['children'], "Child should be hidden"
        print(f"✓ Child is hidden from API response")

        # Verify child still exists in database
        with driver.session(database=testenv.DATABASE) as session:
            result = session.run("""
                MATCH (parent:Person {id: $parent_id})
                OPTIONAL MATCH (parent)-[:PARENT_OF]->(c:Person)
                RETURN collect(c.id) as children
            """, parent_id=child_person_id)
            record = result.single()
            assert child_id in record['children'], "Child should still exist in DB"
            print(f"✓ Child still exists in database (soft delete)")

        # ===================================================================
        # STEP 6: Verify HiddenRelationship nodes exist
        # ===================================================================
        print_section("STEP 6: Verifying HiddenRelationship nodes exist")

        with driver.session(database=testenv.DATABASE) as session:
            result = session.run("""
                MATCH (h:HiddenRelationship {userId: $user_id})
                RETURN count(h) as count
            """, user_id=user_id)
            record = result.single()
            hidden_count = record['count']
            assert hidden_count == 2, f"Should have 2 hidden relationships, found {hidden_count}"
            print(f"✓ Found {hidden_count} HiddenRelationship nodes in database")

        # ===================================================================
        # STEP 7: Cleanup
        # ===================================================================
        print_section("STEP 7: Cleanup")

        # Delete HiddenRelationship nodes
        with driver.session(database=testenv.DATABASE) as session:
            session.run("""
                MATCH (h:HiddenRelationship {userId: $user_id})
                DELETE h
            """, user_id=user_id)

        cleanup_test_data(driver)
        print("✓ Cleaned up test data")

        # ===================================================================
        # SUCCESS
        # ===================================================================
        print("\n" + "=" * 70)
        print("ALL SOFT DELETE RELATIONSHIP TESTS PASSED!")
        print("=" * 70)

    except AssertionError as e:
        print(f"\n✗ Test failed: {e}")
        cleanup_test_data(driver)
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        cleanup_test_data(driver)
        sys.exit(1)
    finally:
        driver.close()

if __name__ == "__main__":
    main()
