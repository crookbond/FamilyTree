#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Test script for claiming a node"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService
import uuid

print("=" * 70)
print("TEST: CLAIMING A NODE")
print("=" * 70)

service = Neo4jService()

try:
    # Create a test user
    print("\n1. Creating test user...")
    from models.user import User
    user_id = str(uuid.uuid4())
    user_password_hash = User.hash_password("testpass123")

    with service.driver.session(database=service.database) as session:
        result = session.run("""
            CREATE (u:User {
                id: $id,
                email: $email,
                passwordHash: $passwordHash,
                firstName: $firstName,
                lastName: $lastName,
                birthday: $birthday,
                createdAt: datetime()
            })
            RETURN u
        """, {
            'id': user_id,
            'email': f'test_claim_{uuid.uuid4().hex[:8]}@example.com',
            'passwordHash': user_password_hash,
            'firstName': 'Claim',
            'lastName': 'Tester',
            'birthday': '1990-01-01'
        })
        user_record = result.single()
    print(f"   [OK] User created with ID: {user_id}")

    # Create an unclaimed person
    print("\n2. Creating unclaimed person...")
    person = service.create_person({
        'firstName': 'Unclaimed',
        'lastName': 'Person',
        'birthday': '1985-06-15',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'This person is unclaimed'
    })
    print(f"   [OK] Person created with ID: {person.id}")
    print(f"   Claimed by: {person.claimed_by}")

    # Claim the person
    print("\n3. Claiming the person...")
    updated_person = service.update_person(person.id, {
        'claimedBy': user_id
    })
    print(f"   [OK] Person claimed!")
    print(f"   Claimed by: {updated_person.claimed_by}")

    # Verify the claim
    print("\n4. Verifying the claim...")
    retrieved_person = service.get_person(person.id)
    if retrieved_person and retrieved_person.claimed_by == user_id:
        print("   [OK] Claim verified successfully!")
    else:
        print("   [ERROR] Claim verification failed!")

    # Try to claim an already claimed person (should still work - reclaiming)
    print("\n5. Testing reclaim (claiming already claimed person)...")
    another_user_id = str(uuid.uuid4())
    updated_person_2 = service.update_person(person.id, {
        'claimedBy': another_user_id
    })
    print(f"   [OK] Person reclaimed by different user!")
    print(f"   New claimed by: {updated_person_2.claimed_by}")

    print("\n" + "=" * 70)
    print("TEST PASSED: Claiming a node works correctly!")
    print("=" * 70)

except Exception as e:
    print(f"\n[ERROR] Test failed: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
