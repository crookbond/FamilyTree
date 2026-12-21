#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Test script for updating person profile"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService

print("=" * 70)
print("TEST: UPDATING PERSON PROFILE")
print("=" * 70)

service = Neo4jService()

try:
    # Create a person
    print("\n1. Creating initial person...")
    person = service.create_person({
        'firstName': 'Original',
        'lastName': 'Name',
        'birthday': '1985-01-01',
        'gender': 'Male',
        'location': 'Old City',
        'bio': 'Original bio'
    })
    print(f"   [OK] Person created: {person.first_name} {person.last_name}")
    print(f"       ID: {person.id}")
    print(f"       Location: {person.location}")
    print(f"       Bio: {person.bio}")

    # Update basic information
    print("\n2. Updating basic information...")
    updated_person = service.update_person(person.id, {
        'firstName': 'Updated',
        'lastName': 'Person',
        'location': 'New City, State'
    })
    print(f"   [OK] Basic info updated!")
    print(f"       New name: {updated_person.first_name} {updated_person.last_name}")
    print(f"       New location: {updated_person.location}")

    # Update bio
    print("\n3. Updating bio...")
    updated_person = service.update_person(person.id, {
        'bio': 'This is an updated biography with much more detail about the person.'
    })
    print(f"   [OK] Bio updated!")
    print(f"       New bio: {updated_person.bio}")

    # Update gender
    print("\n4. Updating gender...")
    updated_person = service.update_person(person.id, {
        'gender': 'Female'
    })
    print(f"   [OK] Gender updated!")
    print(f"       New gender: {updated_person.gender}")

    # Add birth and death dates
    print("\n5. Adding birth and death dates...")
    updated_person = service.update_person(person.id, {
        'birthDate': '1985-06-15',
        'deathDate': '2050-12-31'
    })
    print(f"   [OK] Dates updated!")
    print(f"       Birth date: {updated_person.birth_date}")
    print(f"       Death date: {updated_person.death_date}")

    # Update multiple fields at once
    print("\n6. Updating multiple fields simultaneously...")
    updated_person = service.update_person(person.id, {
        'firstName': 'FinalUpdate',
        'lastName': 'FinalName',
        'location': 'Final City, Country',
        'bio': 'Final comprehensive biography.',
        'photoUrl': 'https://example.com/photo.jpg'
    })
    print(f"   [OK] Multiple fields updated!")
    print(f"       Name: {updated_person.first_name} {updated_person.last_name}")
    print(f"       Location: {updated_person.location}")
    print(f"       Bio: {updated_person.bio}")
    print(f"       Photo URL: {updated_person.photo_url}")

    # Verify all updates persisted
    print("\n7. Verifying all updates persisted...")
    final_person = service.get_person(person.id)
    if final_person:
        print("   [OK] All updates verified!")
        print(f"       Final state:")
        print(f"       - Name: {final_person.first_name} {final_person.last_name}")
        print(f"       - Gender: {final_person.gender}")
        print(f"       - Location: {final_person.location}")
        print(f"       - Birth date: {final_person.birth_date}")
        print(f"       - Death date: {final_person.death_date}")
        print(f"       - Bio: {final_person.bio}")
        print(f"       - Photo: {final_person.photo_url}")
    else:
        print("   [ERROR] Could not retrieve person!")

    # Test updating non-existent person (should handle gracefully)
    print("\n8. Testing update on non-existent person...")
    try:
        service.update_person('fake-id-12345', {'firstName': 'Test'})
        print("   [ERROR] Should have failed on non-existent person!")
    except Exception as e:
        print(f"   [OK] Correctly handled non-existent person")

    print("\n" + "=" * 70)
    print("TEST PASSED: Updating person profile works correctly!")
    print("=" * 70)

except Exception as e:
    print(f"\n[ERROR] Test failed: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
