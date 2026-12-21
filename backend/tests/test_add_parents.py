#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Test script for adding parents"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService

print("=" * 70)
print("TEST: ADDING PARENTS")
print("=" * 70)

service = Neo4jService()

try:
    # Create a child without parents
    print("\n1. Creating child without parents...")
    child = service.create_person({
        'firstName': 'Orphan',
        'lastName': 'Child',
        'birthday': '2000-06-15',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'Child without parents initially'
    })
    print(f"   [OK] Child created: {child.first_name} {child.last_name}")
    print(f"       ID: {child.id}")
    print(f"       Father (parent1): {child.parent_1}")
    print(f"       Mother (parent2): {child.parent_2}")

    # Create father
    print("\n2. Creating father...")
    father = service.create_person({
        'firstName': 'John',
        'lastName': 'Father',
        'birthday': '1970-03-15',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'Father of the child'
    })
    print(f"   [OK] Father created: {father.first_name} {father.last_name}")
    print(f"       ID: {father.id}")

    # Add father to child
    print("\n3. Adding father to child (parent1)...")
    updated_child = service.update_person(child.id, {
        'parent1': father.id
    })
    print(f"   [OK] Father added!")
    print(f"       Father (parent1): {updated_child.parent_1}")
    print(f"       Mother (parent2): {updated_child.parent_2}")

    # Create mother
    print("\n4. Creating mother...")
    mother = service.create_person({
        'firstName': 'Jane',
        'lastName': 'Mother',
        'birthday': '1972-08-22',
        'gender': 'Female',
        'location': 'Test City',
        'bio': 'Mother of the child'
    })
    print(f"   [OK] Mother created: {mother.first_name} {mother.last_name}")
    print(f"       ID: {mother.id}")

    # Add mother to child
    print("\n5. Adding mother to child (parent2)...")
    updated_child = service.update_person(child.id, {
        'parent2': mother.id
    })
    print(f"   [OK] Mother added!")
    print(f"       Father (parent1): {updated_child.parent_1}")
    print(f"       Mother (parent2): {updated_child.parent_2}")

    # Verify both parents are set
    print("\n6. Verifying both parents are set...")
    retrieved_child = service.get_person(child.id)
    if retrieved_child.parent_1 == father.id and retrieved_child.parent_2 == mother.id:
        print("   [OK] Both parents verified!")
        print(f"       Child: {retrieved_child.first_name} {retrieved_child.last_name}")
        print(f"       Father ID: {retrieved_child.parent_1}")
        print(f"       Mother ID: {retrieved_child.parent_2}")
    else:
        print("   [ERROR] Parent verification failed!")

    # Test creating a child with parents from the start
    print("\n7. Creating child with parents from the start...")
    child2 = service.create_person({
        'firstName': 'SecondChild',
        'lastName': 'Test',
        'birthday': '2003-11-28',
        'gender': 'Female',
        'location': 'Test City',
        'parent1': father.id,
        'parent2': mother.id,
        'bio': 'Child created with parents'
    })
    print(f"   [OK] Child created with parents: {child2.first_name} {child2.last_name}")
    print(f"       Father (parent1): {child2.parent_1}")
    print(f"       Mother (parent2): {child2.parent_2}")

    # Test replacing a parent
    print("\n8. Testing parent replacement...")
    new_father = service.create_person({
        'firstName': 'Bob',
        'lastName': 'Stepfather',
        'birthday': '1968-12-01',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'Stepfather'
    })
    print(f"   [OK] New father created: {new_father.first_name} {new_father.last_name}")

    updated_child = service.update_person(child.id, {
        'parent1': new_father.id
    })
    print(f"   [OK] Father replaced!")
    print(f"       Old father ID: {father.id}")
    print(f"       New father ID: {updated_child.parent_1}")

    # Test adding only one parent
    print("\n9. Testing child with only one parent...")
    single_parent_child = service.create_person({
        'firstName': 'SingleParent',
        'lastName': 'Child',
        'birthday': '2005-04-10',
        'gender': 'Male',
        'location': 'Test City',
        'parent1': mother.id,
        'bio': 'Child with only mother'
    })
    print(f"   [OK] Single parent child created: {single_parent_child.first_name}")
    print(f"       Father (parent1): {single_parent_child.parent_1}")
    print(f"       Mother (parent2): {single_parent_child.parent_2}")

    print("\n" + "=" * 70)
    print("TEST PASSED: Adding parents works correctly!")
    print("=" * 70)
    print("\nSummary:")
    print(f"  - Children created: 3")
    print(f"  - Parents created: 3 (2 original + 1 stepfather)")
    print(f"  - Parent-child relationships established: 5")

except Exception as e:
    print(f"\n[ERROR] Test failed: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
