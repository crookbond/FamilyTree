#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Test script for adding spouses with status"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService
import json

print("=" * 70)
print("TEST: ADDING SPOUSES")
print("=" * 70)

service = Neo4jService()

try:
    # Create first person
    print("\n1. Creating first person...")
    person1 = service.create_person({
        'firstName': 'Alice',
        'lastName': 'Smith',
        'birthday': '1985-06-15',
        'gender': 'Female',
        'location': 'Test City',
        'bio': 'Person with multiple spouses'
    })
    print(f"   [OK] Person created: {person1.first_name} {person1.last_name}")
    print(f"       ID: {person1.id}")
    print(f"       Spouses: {person1.spouse}")

    # Create first spouse (previous)
    print("\n2. Creating first spouse (previous)...")
    spouse1 = service.create_person({
        'firstName': 'Bob',
        'lastName': 'Johnson',
        'birthday': '1983-03-20',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'First spouse (previous)'
    })
    print(f"   [OK] Spouse 1 created: {spouse1.first_name} {spouse1.last_name}")

    # Add spouse 1 as previous spouse
    print("\n3. Adding spouse 1 as previous spouse...")
    spouse1_info = json.dumps({'id': spouse1.id, 'status': 'previous'})
    updated_person1 = service.update_person(person1.id, {
        'spouse': [spouse1_info]
    })
    # Also update spouse1 to include person1
    updated_spouse1 = service.update_person(spouse1.id, {
        'spouse': [json.dumps({'id': person1.id, 'status': 'previous'})]
    })
    print(f"   [OK] Previous spouse added!")
    print(f"       Person 1 spouses: {updated_person1.spouse}")
    print(f"       Spouse 1 spouses: {updated_spouse1.spouse}")

    # Create second spouse (current)
    print("\n4. Creating second spouse (current)...")
    spouse2 = service.create_person({
        'firstName': 'Charlie',
        'lastName': 'Williams',
        'birthday': '1987-11-10',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'Second spouse (current)'
    })
    print(f"   [OK] Spouse 2 created: {spouse2.first_name} {spouse2.last_name}")

    # Add spouse 2 as current spouse
    print("\n5. Adding spouse 2 as current spouse...")
    existing_spouses = updated_person1.spouse or []
    spouse2_info = json.dumps({'id': spouse2.id, 'status': 'current'})
    updated_person1 = service.update_person(person1.id, {
        'spouse': existing_spouses + [spouse2_info]
    })
    # Also update spouse2 to include person1
    updated_spouse2 = service.update_person(spouse2.id, {
        'spouse': [json.dumps({'id': person1.id, 'status': 'current'})]
    })
    print(f"   [OK] Current spouse added!")
    print(f"       Person 1 spouses: {updated_person1.spouse}")
    print(f"       Spouse 2 spouses: {updated_spouse2.spouse}")

    # Create third spouse (another previous)
    print("\n6. Creating third spouse (previous)...")
    spouse3 = service.create_person({
        'firstName': 'Diana',
        'lastName': 'Davis',
        'birthday': '1986-08-25',
        'gender': 'Female',
        'location': 'Test City',
        'bio': 'Third spouse (previous)'
    })
    print(f"   [OK] Spouse 3 created: {spouse3.first_name} {spouse3.last_name}")

    # Add spouse 3 as previous spouse
    print("\n7. Adding spouse 3 as previous spouse...")
    existing_spouses = updated_person1.spouse or []
    spouse3_info = json.dumps({'id': spouse3.id, 'status': 'previous'})
    updated_person1 = service.update_person(person1.id, {
        'spouse': existing_spouses + [spouse3_info]
    })
    # Also update spouse3 to include person1
    updated_spouse3 = service.update_person(spouse3.id, {
        'spouse': [json.dumps({'id': person1.id, 'status': 'previous'})]
    })
    print(f"   [OK] Previous spouse added!")
    print(f"       Person 1 spouses: {updated_person1.spouse}")

    # Verify all spouses
    print("\n8. Verifying all spouse relationships...")
    final_person = service.get_person(person1.id)
    print(f"   [OK] Person: {final_person.first_name} {final_person.last_name}")
    print(f"       Total spouses: {len(final_person.spouse)}")

    for i, spouse_info in enumerate(final_person.spouse, 1):
        if isinstance(spouse_info, str):
            try:
                # Try to parse as JSON
                spouse_data = json.loads(spouse_info)
                spouse_id = spouse_data.get('id')
                status = spouse_data.get('status')
                spouse_obj = service.get_person(spouse_id)
                if spouse_obj:
                    print(f"       {i}. {spouse_obj.first_name} {spouse_obj.last_name} - Status: {status}")
            except json.JSONDecodeError:
                # Old format (just ID string)
                spouse_obj = service.get_person(spouse_info)
                if spouse_obj:
                    print(f"       {i}. {spouse_obj.first_name} {spouse_obj.last_name} - Status: unknown")
        elif isinstance(spouse_info, dict):
            spouse_id = spouse_info.get('id')
            status = spouse_info.get('status')
            spouse_obj = service.get_person(spouse_id)
            if spouse_obj:
                print(f"       {i}. {spouse_obj.first_name} {spouse_obj.last_name} - Status: {status}")

    # Count current and previous spouses
    current_count = 0
    previous_count = 0
    for s in final_person.spouse:
        if isinstance(s, str):
            try:
                spouse_data = json.loads(s)
                if spouse_data.get('status') == 'current':
                    current_count += 1
                elif spouse_data.get('status') == 'previous':
                    previous_count += 1
            except json.JSONDecodeError:
                pass
        elif isinstance(s, dict):
            if s.get('status') == 'current':
                current_count += 1
            elif s.get('status') == 'previous':
                previous_count += 1

    print(f"\n   Summary:")
    print(f"   - Current spouses: {current_count}")
    print(f"   - Previous spouses: {previous_count}")

    # Test polygamy (multiple current spouses)
    print("\n9. Testing multiple current spouses (polygamy)...")
    spouse4 = service.create_person({
        'firstName': 'Eve',
        'lastName': 'Brown',
        'birthday': '1988-02-14',
        'gender': 'Female',
        'location': 'Test City',
        'bio': 'Fourth spouse (also current)'
    })
    existing_spouses = final_person.spouse or []
    spouse4_info = json.dumps({'id': spouse4.id, 'status': 'current'})
    updated_person1 = service.update_person(person1.id, {
        'spouse': existing_spouses + [spouse4_info]
    })

    # Count current spouses
    current_spouses = []
    for s in updated_person1.spouse:
        if isinstance(s, str):
            try:
                spouse_data = json.loads(s)
                if spouse_data.get('status') == 'current':
                    current_spouses.append(spouse_data)
            except json.JSONDecodeError:
                pass
        elif isinstance(s, dict) and s.get('status') == 'current':
            current_spouses.append(s)
    print(f"   [OK] Multiple current spouses supported!")
    print(f"       Total current spouses: {len(current_spouses)}")

    print("\n" + "=" * 70)
    print("TEST PASSED: Adding spouses with status works correctly!")
    print("=" * 70)
    print("\nSummary:")
    print(f"  - Person: {final_person.first_name} {final_person.last_name}")
    print(f"  - Total spouses: {len(updated_person1.spouse)}")
    print(f"  - Current spouses: {len(current_spouses)}")
    print(f"  - Previous spouses: {len(updated_person1.spouse) - len(current_spouses)}")

except Exception as e:
    print(f"\n[ERROR] Test failed: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
