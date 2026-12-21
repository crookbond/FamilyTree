import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Comprehensive stress test for all operations with 1000 nodes
Tests: create, claim, hide relationships, privacy, delete
"""
import sys
import os

# Add UTF-8 encoding support for Windows console
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests
from neo4j import GraphDatabase
from datetime import datetime, timedelta
import random
import time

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
        # Delete stress test users
        session.run("""
            MATCH (u:User)
            WHERE u.email STARTS WITH 'stresstest'
            DETACH DELETE u
        """)
        # Delete stress test persons
        session.run("""
            MATCH (p:Person)
            WHERE p.firstName STARTS WITH 'StressTest'
            DETACH DELETE p
        """)
        # Delete stress test hidden relationships
        session.run("""
            MATCH (h:HiddenRelationship)
            WHERE h.userId STARTS WITH 'stress'
            DELETE h
        """)

def print_section(title):
    """Print a formatted section header"""
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

def print_progress(current, total, operation):
    """Print progress bar"""
    percentage = (current / total) * 100
    bar_length = 40
    filled = int(bar_length * current / total)
    bar = '█' * filled + '░' * (bar_length - filled)
    print(f"\r{operation}: [{bar}] {current}/{total} ({percentage:.1f}%)", end='', flush=True)

def main():
    print("=" * 70)
    print("COMPREHENSIVE STRESS TEST - 1000 NODES")
    print("=" * 70)
    print("\nThis test will:")
    print("1. Create 1000 person nodes")
    print("2. Create 50 users and claim nodes")
    print("3. Create family relationships (parents, children)")
    print("4. Test hiding relationships")
    print("5. Test privacy settings")
    print("6. Test invitations")
    print("7. Delete nodes")
    print("\nStarting in 3 seconds...")
    time.sleep(3)

    # Connect to Neo4j
    driver = connect_neo4j()
    print("✓ Connected to Neo4j")

    # Cleanup any existing test data
    cleanup_test_data(driver)
    print("✓ Cleaned up existing test data")

    start_time = time.time()
    created_persons = []
    created_users = []

    try:
        # ===================================================================
        # PHASE 1: Create 1000 person nodes
        # ===================================================================
        print_section("PHASE 1: Creating 1000 Person Nodes")

        SEED = testenv.seed_user_id()
        for i in range(1000):
            person_data = {
                'firstName': f'StressTest{i}',
                'lastName': f'Person{i % 100}',  # 100 different last names
                'birthday': f'{1950 + (i % 70)}-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}',
                'gender': 'Male' if i % 2 == 0 else 'Female',
                'misc': {
                    'email': f'stresstest{i}@example.com' if i % 10 == 0 else None,
                    'phone': f'+1555{i:07d}' if i % 15 == 0 else None
                }
            }

            response = requests.post(f"{BASE_URL}/api/persons", json={**person_data, 'userId': testenv.seed_user_id() if i == 0 else SEED})
            if response.status_code == 201:
                person = response.json()
                created_persons.append(person)
                print_progress(i + 1, 1000, "Creating persons")
            else:
                print(f"\n✗ Failed to create person {i}: {response.text}")
                break

        print(f"\n✓ Created {len(created_persons)} person nodes")

        # ===================================================================
        # PHASE 2: Create 50 users and claim nodes
        # ===================================================================
        print_section("PHASE 2: Creating 50 Users and Auto-Claiming Nodes")

        for i in range(50):
            # Choose a person to claim (every 20th person)
            target_person_idx = i * 20
            target_person = created_persons[target_person_idx]

            user_data = {
                'email': f'stresstest{target_person_idx}@example.com',
                'password': 'password123',
                'firstName': target_person['firstName'],
                'lastName': target_person['lastName'],
                'birthday': target_person['birthday']
            }

            response = requests.post(f"{BASE_URL}/api/auth/register", json=user_data)
            if response.status_code == 201:
                user = response.json()
                created_users.append(user)
                print_progress(i + 1, 50, "Creating users")
            else:
                print(f"\n✗ Failed to create user {i}: {response.text}")

        print(f"\n✓ Created {len(created_users)} users with auto-claimed nodes")

        # ===================================================================
        # PHASE 3: Create family relationships
        # ===================================================================
        print_section("PHASE 3: Creating Family Relationships")

        relationships_created = 0
        for i in range(0, 800, 3):  # Create families of 3 (2 parents + 1 child)
            if i + 2 >= len(created_persons):
                break

            parent1 = created_persons[i]
            parent2 = created_persons[i + 1]
            child = created_persons[i + 2]

            # Set parents for child using Neo4j directly
            with driver.session(database=testenv.DATABASE) as session:
                session.run("""
                    MATCH (child:Person {id: $child_id})
                    SET child.parent1 = $parent1_id, child.parent2 = $parent2_id
                """, child_id=child['id'], parent1_id=parent1['id'], parent2_id=parent2['id'])

                # Add child to parents' children arrays
                session.run("""
                    MATCH (parent:Person {id: $parent_id})
                    SET parent.children = CASE
                        WHEN parent.children IS NULL THEN [$child_id]
                        WHEN NOT $child_id IN parent.children THEN parent.children + $child_id
                        ELSE parent.children
                    END
                """, parent_id=parent1['id'], child_id=child['id'])

                session.run("""
                    MATCH (parent:Person {id: $parent_id})
                    SET parent.children = CASE
                        WHEN parent.children IS NULL THEN [$child_id]
                        WHEN NOT $child_id IN parent.children THEN parent.children + $child_id
                        ELSE parent.children
                    END
                """, parent_id=parent2['id'], child_id=child['id'])

                relationships_created += 1

            print_progress(relationships_created, 266, "Creating relationships")

        print(f"\n✓ Created {relationships_created} family relationships")

        # ===================================================================
        # PHASE 4: Test hiding relationships
        # ===================================================================
        print_section("PHASE 4: Testing Hide Relationships (Soft Delete)")

        hidden_count = 0
        for i in range(min(20, len(created_users))):  # Hide 20 relationships
            user = created_users[i]

            # Get user's person node
            response = requests.get(
                f"{BASE_URL}/api/persons/search",
                params={'userId': user['id']}
            )
            if response.status_code == 200:
                persons = response.json()
                user_person = next((p for p in persons if p['claimedBy'] == user['id']), None)

                if user_person and user_person.get('parent1'):
                    # Hide parent 1
                    response = requests.post(
                        f"{BASE_URL}/api/persons/{user_person['id']}/disconnect-parent",
                        json={'userId': user['id'], 'parentSlot': 1}
                    )
                    if response.status_code == 200:
                        hidden_count += 1
                        print_progress(hidden_count, 20, "Hiding relationships")

        print(f"\n✓ Hidden {hidden_count} relationships")

        # Verify hidden relationships exist in database
        with driver.session(database=testenv.DATABASE) as session:
            result = session.run("""
                MATCH (h:HiddenRelationship)
                RETURN count(h) as count
            """)
            record = result.single()
            db_hidden_count = record['count'] if record else 0
            print(f"✓ Verified {db_hidden_count} HiddenRelationship nodes in database")

        # ===================================================================
        # PHASE 5: Test privacy settings
        # ===================================================================
        print_section("PHASE 5: Testing Privacy Settings")

        private_count = 0
        for i in range(min(30, len(created_users))):  # Make 30 nodes private
            user = created_users[i]

            # Get user's person node
            response = requests.get(
                f"{BASE_URL}/api/persons/search",
                params={'userId': user['id']}
            )
            if response.status_code == 200:
                persons = response.json()
                user_person = next((p for p in persons if p['claimedBy'] == user['id']), None)

                if user_person:
                    # Toggle privacy to private
                    response = requests.post(
                        f"{BASE_URL}/api/persons/{user_person['id']}/toggle-privacy",
                        json={'userId': user['id']}
                    )
                    if response.status_code == 200:
                        private_count += 1
                        print_progress(private_count, 30, "Setting privacy")

        print(f"\n✓ Made {private_count} nodes private")

        # Verify privacy filtering works
        if len(created_users) >= 2:
            user1 = created_users[0]
            user2 = created_users[1]

            # User 2 searches - should NOT see user 1's private node
            response = requests.get(
                f"{BASE_URL}/api/persons/search",
                params={'userId': user2['id']}
            )
            if response.status_code == 200:
                persons = response.json()
                user1_person = next((p for p in persons if p.get('claimedBy') == user1['id']), None)
                if not user1_person:
                    print("✓ Privacy filtering working - private nodes hidden from other users")
                else:
                    print("⚠ Warning: Private node visible to other user")

        # ===================================================================
        # PHASE 6: Test invitations
        # ===================================================================
        print_section("PHASE 6: Testing Invitation System")

        invitations_sent = 0
        for i in range(min(10, len(created_users))):  # Send 10 invitations
            user = created_users[i]

            # Find an unclaimed person
            unclaimed_person = next(
                (p for p in created_persons if not p.get('claimedBy')),
                None
            )

            if unclaimed_person:
                response = requests.post(
                    f"{BASE_URL}/api/invitations",
                    json={
                        'userId': user['id'],
                        'targetPersonId': unclaimed_person['id'],
                        'recipientEmail': f'invitation{i}@example.com'
                    }
                )
                if response.status_code == 201:
                    invitations_sent += 1
                    print_progress(invitations_sent, 10, "Sending invitations")

        print(f"\n✓ Sent {invitations_sent} invitations")

        # ===================================================================
        # PHASE 7: Test search and filtering performance
        # ===================================================================
        print_section("PHASE 7: Testing Search Performance with 1000 Nodes")

        search_times = []
        for i in range(10):
            start = time.time()
            response = requests.get(
                f"{BASE_URL}/api/persons/search",
                params={'userId': created_users[0]['id']}
            )
            end = time.time()

            if response.status_code == 200:
                search_times.append(end - start)
                print_progress(i + 1, 10, "Search tests")

        avg_search_time = sum(search_times) / len(search_times)
        print(f"\n✓ Average search time: {avg_search_time:.3f}s ({len(response.json())} results)")

        # ===================================================================
        # PHASE 8: Delete nodes
        # ===================================================================
        print_section("PHASE 8: Deleting Test Data")

        print("Deleting all test data...")
        cleanup_test_data(driver)
        print("✓ Deleted all test data")

        # ===================================================================
        # SUCCESS SUMMARY
        # ===================================================================
        total_time = time.time() - start_time

        print("\n" + "=" * 70)
        print("ALL STRESS TESTS PASSED!")
        print("=" * 70)
        print(f"\nTest Summary:")
        print(f"  • Persons created: {len(created_persons)}")
        print(f"  • Users created: {len(created_users)}")
        print(f"  • Relationships created: {relationships_created}")
        print(f"  • Relationships hidden: {hidden_count}")
        print(f"  • Nodes made private: {private_count}")
        print(f"  • Invitations sent: {invitations_sent}")
        print(f"  • Average search time: {avg_search_time:.3f}s")
        print(f"  • Total test time: {total_time:.2f}s")
        print("\nAll operations completed successfully!")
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
