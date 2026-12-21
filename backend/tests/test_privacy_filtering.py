import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Test privacy filtering for private person nodes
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
            WHERE u.email IN ['privacytest1@test.com', 'privacytest2@test.com']
            DETACH DELETE u
        """)
        # Delete test persons
        session.run("""
            MATCH (p:Person)
            WHERE p.firstName IN ['PrivacyTest1', 'PrivacyTest2']
            DETACH DELETE p
        """)

def print_section(title):
    """Print a formatted section header"""
    print("\n" + "-" * 70)
    print(title)
    print("-" * 70)

def main():
    print("=" * 70)
    print("PRIVACY FILTERING TEST")
    print("=" * 70)

    # Connect to Neo4j
    driver = connect_neo4j()
    print("✓ Connected to Neo4j")

    # Cleanup any existing test data
    cleanup_test_data(driver)
    print("✓ Cleaned up test data")

    try:
        # ===================================================================
        # STEP 1: Create two test users
        # ===================================================================
        print_section("STEP 1: Creating two test users")

        user1_data = {
            'email': 'privacytest1@test.com',
            'password': 'password123',
            'firstName': 'PrivacyTest1',
            'lastName': 'User',
            'birthday': '1990-01-01'
        }

        response = requests.post(f"{BASE_URL}/api/auth/register", json=user1_data)
        assert response.status_code == 201, f"User 1 registration failed: {response.text}"
        user1 = response.json()
        print(f"✓ User 1 created: {user1['firstName']} {user1['lastName']}")
        print(f"  User ID: {user1['id']}")
        print(f"  Person ID: {user1['person']['id']}")

        user2_data = {
            'email': 'privacytest2@test.com',
            'password': 'password123',
            'firstName': 'PrivacyTest2',
            'lastName': 'User',
            'birthday': '1991-01-01'
        }

        response = requests.post(f"{BASE_URL}/api/auth/register", json=user2_data)
        assert response.status_code == 201, f"User 2 registration failed: {response.text}"
        user2 = response.json()
        print(f"✓ User 2 created: {user2['firstName']} {user2['lastName']}")
        print(f"  User ID: {user2['id']}")
        print(f"  Person ID: {user2['person']['id']}")

        # ===================================================================
        # STEP 2: Make User 1's person node private
        # ===================================================================
        print_section("STEP 2: Making User 1's person node private")

        response = requests.post(
            f"{BASE_URL}/api/persons/{user1['person']['id']}/toggle-privacy",
            json={'userId': user1['id']}
        )
        assert response.status_code == 200, f"Failed to toggle privacy: {response.text}"
        result = response.json()
        assert result['person']['isPrivate'] == True, "Person should be private"
        print(f"✓ User 1's person node is now private")

        # ===================================================================
        # STEP 3: Test search_persons filtering
        # ===================================================================
        print_section("STEP 3: Testing search_persons filtering")

        # User 1 searches (should see own private node)
        response = requests.get(
            f"{BASE_URL}/api/persons/search",
            params={'userId': user1['id']}
        )
        assert response.status_code == 200, f"Search failed for User 1: {response.text}"
        persons = response.json()
        user1_person_ids = [p['id'] for p in persons]
        assert user1['person']['id'] in user1_person_ids, "User 1 should see own private node"
        print(f"✓ User 1 can see own private node in search (found {len(persons)} persons)")

        # User 2 searches (should NOT see User 1's private node)
        response = requests.get(
            f"{BASE_URL}/api/persons/search",
            params={'userId': user2['id']}
        )
        assert response.status_code == 200, f"Search failed for User 2: {response.text}"
        persons = response.json()
        user2_person_ids = [p['id'] for p in persons]
        assert user1['person']['id'] not in user2_person_ids, "User 2 should NOT see User 1's private node"
        print(f"✓ User 2 cannot see User 1's private node in search (found {len(persons)} persons)")

        # ===================================================================
        # STEP 4: Test get_person filtering
        # ===================================================================
        print_section("STEP 4: Testing get_person filtering")

        # User 1 gets own private node (should succeed)
        response = requests.get(
            f"{BASE_URL}/api/persons/{user1['person']['id']}",
            params={'userId': user1['id']}
        )
        assert response.status_code == 200, f"Get person failed for User 1: {response.text}"
        person = response.json()
        assert person['id'] == user1['person']['id'], "Should return User 1's person"
        print(f"✓ User 1 can get own private node")

        # User 2 tries to get User 1's private node (should fail)
        response = requests.get(
            f"{BASE_URL}/api/persons/{user1['person']['id']}",
            params={'userId': user2['id']}
        )
        assert response.status_code == 404, f"User 2 should not access User 1's private node"
        print(f"✓ User 2 cannot get User 1's private node (404)")

        # User 1 can see User 2's public node
        response = requests.get(
            f"{BASE_URL}/api/persons/{user2['person']['id']}",
            params={'userId': user1['id']}
        )
        assert response.status_code == 200, f"User 1 should see User 2's public node: {response.text}"
        person = response.json()
        assert person['id'] == user2['person']['id'], "Should return User 2's person"
        print(f"✓ User 1 can get User 2's public node")

        # ===================================================================
        # STEP 5: Toggle privacy back to public
        # ===================================================================
        print_section("STEP 5: Toggling privacy back to public")

        response = requests.post(
            f"{BASE_URL}/api/persons/{user1['person']['id']}/toggle-privacy",
            json={'userId': user1['id']}
        )
        assert response.status_code == 200, f"Failed to toggle privacy: {response.text}"
        result = response.json()
        assert result['person']['isPrivate'] == False, "Person should be public"
        print(f"✓ User 1's person node is now public")

        # User 2 can now see User 1's node
        response = requests.get(
            f"{BASE_URL}/api/persons/{user1['person']['id']}",
            params={'userId': user2['id']}
        )
        assert response.status_code == 200, f"User 2 should now see User 1's public node: {response.text}"
        print(f"✓ User 2 can now get User 1's public node")

        # ===================================================================
        # STEP 6: Cleanup
        # ===================================================================
        print_section("STEP 6: Cleanup")
        cleanup_test_data(driver)
        print("✓ Cleaned up test data")

        # ===================================================================
        # SUCCESS
        # ===================================================================
        print("\n" + "=" * 70)
        print("ALL PRIVACY FILTERING TESTS PASSED!")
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
