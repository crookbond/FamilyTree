import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Test email invitation system functionality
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
            WHERE u.email IN ['inviter@test.com', 'invitee@test.com']
            DETACH DELETE u
        """)
        # Delete test persons
        session.run("""
            MATCH (p:Person)
            WHERE p.firstName IN ['InviterTest', 'UnclaimedPerson']
            DETACH DELETE p
        """)
        # Delete test invitations
        session.run("""
            MATCH (i:Invitation)
            WHERE i.recipientEmail = 'invitee@test.com'
            DELETE i
        """)

def print_section(title):
    """Print a formatted section header"""
    print("\n" + "-" * 70)
    print(title)
    print("-" * 70)

def main():
    print("=" * 70)
    print("EMAIL INVITATION SYSTEM TEST")
    print("=" * 70)

    # Connect to Neo4j
    driver = connect_neo4j()
    print("✓ Connected to Neo4j")

    # Cleanup any existing test data
    cleanup_test_data(driver)
    print("✓ Cleaned up test data")

    try:
        # ===================================================================
        # STEP 1: Create inviter user and unclaimed person
        # ===================================================================
        print_section("STEP 1: Creating inviter user and unclaimed person")

        inviter_data = {
            'email': 'inviter@test.com',
            'password': 'password123',
            'firstName': 'InviterTest',
            'lastName': 'User',
            'birthday': '1990-01-01'
        }

        response = requests.post(f"{BASE_URL}/api/auth/register", json=inviter_data)
        assert response.status_code == 201, f"Inviter registration failed: {response.text}"
        inviter = response.json()
        inviter_id = inviter['id']
        print(f"✓ Inviter created: {inviter['firstName']} {inviter['lastName']}")
        print(f"  User ID: {inviter_id}")

        # Create unclaimed person node
        unclaimed_person_data = {
            'firstName': 'UnclaimedPerson',
            'lastName': 'TestUser',
            'birthday': '1995-01-01',
            'userId': inviter_id
        }
        response = requests.post(f"{BASE_URL}/api/persons", json=unclaimed_person_data)
        assert response.status_code == 201, f"Unclaimed person creation failed: {response.text}"
        unclaimed_person = response.json()
        unclaimed_person_id = unclaimed_person['id']
        print(f"✓ Unclaimed person created: {unclaimed_person['firstName']} {unclaimed_person['lastName']}")
        print(f"  Person ID: {unclaimed_person_id}")

        # Verify person is unclaimed
        assert unclaimed_person['claimedBy'] is None, "Person should be unclaimed"
        print(f"✓ Verified person is unclaimed")

        # ===================================================================
        # STEP 2: Create invitation
        # ===================================================================
        print_section("STEP 2: Creating invitation")

        invitation_data = {
            'userId': inviter_id,
            'targetPersonId': unclaimed_person_id,
            'recipientEmail': 'invitee@test.com'
        }

        response = requests.post(f"{BASE_URL}/api/invitations", json=invitation_data)
        assert response.status_code == 201, f"Invitation creation failed: {response.text}"
        invitation_result = response.json()
        assert invitation_result['success'] == True, "Invitation should be created successfully"
        invitation = invitation_result['invitation']
        invitation_token = invitation['token']
        print(f"✓ Invitation created successfully")
        print(f"  Token: {invitation_token}")
        print(f"  Recipient: {invitation['recipientEmail']}")
        print(f"  Status: {invitation['status']}")

        # Note: Email service will print invitation details to console (development mode)
        print(f"  Note: Check console for email invitation details (SMTP not configured)")

        # ===================================================================
        # STEP 3: Retrieve invitation by token
        # ===================================================================
        print_section("STEP 3: Retrieving invitation by token")

        response = requests.get(f"{BASE_URL}/api/invitations/{invitation_token}")
        assert response.status_code == 200, f"Get invitation failed: {response.text}"
        result = response.json()
        assert 'invitation' in result, "Should return invitation"
        assert 'person' in result, "Should return person details"
        assert result['invitation']['token'] == invitation_token, "Token should match"
        assert result['person']['id'] == unclaimed_person_id, "Person ID should match"
        print(f"✓ Retrieved invitation by token")
        print(f"  Person: {result['person']['firstName']} {result['person']['lastName']}")

        # ===================================================================
        # STEP 4: Create invitee user
        # ===================================================================
        print_section("STEP 4: Creating invitee user")

        invitee_data = {
            'email': 'invitee@test.com',
            'password': 'password123',
            'firstName': 'InviteeTest',
            'lastName': 'User',
            'birthday': '1992-01-01'
        }

        response = requests.post(f"{BASE_URL}/api/auth/register", json=invitee_data)
        assert response.status_code == 201, f"Invitee registration failed: {response.text}"
        invitee = response.json()
        invitee_id = invitee['id']
        print(f"✓ Invitee created: {invitee['firstName']} {invitee['lastName']}")
        print(f"  User ID: {invitee_id}")

        # ===================================================================
        # STEP 5: Accept invitation
        # ===================================================================
        print_section("STEP 5: Accepting invitation")

        accept_data = {
            'userId': invitee_id
        }

        response = requests.post(
            f"{BASE_URL}/api/invitations/{invitation_token}/accept",
            json=accept_data
        )
        assert response.status_code == 200, f"Accept invitation failed: {response.text}"
        result = response.json()
        assert result['success'] == True, "Invitation should be accepted"
        print(f"✓ Invitation accepted successfully")

        # ===================================================================
        # STEP 6: Verify person is now claimed
        # ===================================================================
        print_section("STEP 6: Verifying person is now claimed")

        response = requests.get(
            f"{BASE_URL}/api/persons/{unclaimed_person_id}",
            params={'userId': invitee_id}
        )
        assert response.status_code == 200, f"Get person failed: {response.text}"
        claimed_person = response.json()
        assert claimed_person['claimedBy'] == invitee_id, "Person should be claimed by invitee"
        print(f"✓ Person is now claimed by invitee")
        print(f"  Claimed by: {claimed_person['claimedBy']}")

        # ===================================================================
        # STEP 7: Verify invitation status is updated
        # ===================================================================
        print_section("STEP 7: Verifying invitation status")

        with driver.session(database=testenv.DATABASE) as session:
            result = session.run("""
                MATCH (i:Invitation {token: $token})
                RETURN i.status as status, i.acceptedAt as acceptedAt
            """, token=invitation_token)
            record = result.single()
            assert record is not None, "Invitation should exist in database"
            assert record['status'] == 'accepted', "Invitation status should be 'accepted'"
            assert record['acceptedAt'] is not None, "Invitation should have acceptedAt timestamp"
            print(f"✓ Invitation status updated to 'accepted'")
            print(f"  Accepted at: {record['acceptedAt']}")

        # ===================================================================
        # STEP 8: Test duplicate acceptance (should fail)
        # ===================================================================
        print_section("STEP 8: Testing duplicate acceptance (should fail)")

        response = requests.post(
            f"{BASE_URL}/api/invitations/{invitation_token}/accept",
            json=accept_data
        )
        assert response.status_code == 400, "Duplicate acceptance should fail"
        print(f"✓ Duplicate acceptance correctly rejected (400)")

        # ===================================================================
        # STEP 9: Test inviting already claimed person (should fail)
        # ===================================================================
        print_section("STEP 9: Testing invitation for already claimed person")

        bad_invitation_data = {
            'userId': inviter_id,
            'targetPersonId': unclaimed_person_id,  # Now claimed
            'recipientEmail': 'another@test.com'
        }

        response = requests.post(f"{BASE_URL}/api/invitations", json=bad_invitation_data)
        assert response.status_code == 400, "Inviting claimed person should fail"
        print(f"✓ Invitation for claimed person correctly rejected (400)")

        # ===================================================================
        # STEP 10: Cleanup
        # ===================================================================
        print_section("STEP 10: Cleanup")
        cleanup_test_data(driver)
        print("✓ Cleaned up test data")

        # ===================================================================
        # SUCCESS
        # ===================================================================
        print("\n" + "=" * 70)
        print("ALL EMAIL INVITATION TESTS PASSED!")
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
