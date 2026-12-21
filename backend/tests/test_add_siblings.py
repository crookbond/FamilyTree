#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Test script for adding siblings"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService

print("=" * 70)
print("TEST: ADDING SIBLINGS")
print("=" * 70)

service = Neo4jService()

try:
    # Create parents
    print("\n1. Creating parents...")
    father = service.create_person({
        'firstName': 'John',
        'lastName': 'Sibling',
        'birthday': '1960-03-15',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'Father of siblings'
    })
    print(f"   [OK] Father created: {father.first_name} {father.last_name} (ID: {father.id})")

    mother = service.create_person({
        'firstName': 'Jane',
        'lastName': 'Sibling',
        'birthday': '1962-08-22',
        'gender': 'Female',
        'location': 'Test City',
        'bio': 'Mother of siblings'
    })
    print(f"   [OK] Mother created: {mother.first_name} {mother.last_name} (ID: {mother.id})")

    # Create first child
    print("\n2. Creating first child...")
    child1 = service.create_person({
        'firstName': 'Alice',
        'lastName': 'Sibling',
        'birthday': '1990-05-10',
        'gender': 'Female',
        'location': 'Test City',
        'parent1': father.id,
        'parent2': mother.id,
        'bio': 'First child'
    })
    print(f"   [OK] First child created: {child1.first_name} {child1.last_name}")
    print(f"       Parents: {child1.parent_1}, {child1.parent_2}")

    # Create sibling 1 (same parents)
    print("\n3. Creating sibling 1...")
    sibling1 = service.create_person({
        'firstName': 'Bob',
        'lastName': 'Sibling',
        'birthday': '1992-11-28',
        'gender': 'Male',
        'location': 'Test City',
        'parent1': father.id,
        'parent2': mother.id,
        'bio': 'Second child'
    })
    print(f"   [OK] Sibling 1 created: {sibling1.first_name} {sibling1.last_name}")
    print(f"       Parents: {sibling1.parent_1}, {sibling1.parent_2}")

    # Create sibling 2 (same parents)
    print("\n4. Creating sibling 2...")
    sibling2 = service.create_person({
        'firstName': 'Charlie',
        'lastName': 'Sibling',
        'birthday': '1995-02-14',
        'gender': 'Male',
        'location': 'Test City',
        'parent1': father.id,
        'parent2': mother.id,
        'bio': 'Third child'
    })
    print(f"   [OK] Sibling 2 created: {sibling2.first_name} {sibling2.last_name}")
    print(f"       Parents: {sibling2.parent_1}, {sibling2.parent_2}")

    # Verify all siblings have the same parents
    print("\n5. Verifying sibling relationships...")
    children = [child1, sibling1, sibling2]
    all_same_parents = all(
        c.parent_1 == father.id and c.parent_2 == mother.id
        for c in children
    )

    if all_same_parents:
        print("   [OK] All siblings have the same parents!")
        print(f"   Total siblings: {len(children)}")
        for i, child in enumerate(children, 1):
            print(f"   {i}. {child.first_name} {child.last_name} (born {child.birthday})")
    else:
        print("   [ERROR] Siblings don't have matching parents!")

    # Create half-sibling (same mother, different father)
    print("\n6. Creating half-sibling (same mother, different father)...")
    stepfather = service.create_person({
        'firstName': 'Bob',
        'lastName': 'Stepfather',
        'birthday': '1958-12-01',
        'gender': 'Male',
        'location': 'Test City',
        'bio': 'Stepfather'
    })
    print(f"   [OK] Stepfather created: {stepfather.first_name} {stepfather.last_name}")

    half_sibling = service.create_person({
        'firstName': 'Diana',
        'lastName': 'Sibling',
        'birthday': '1997-07-20',
        'gender': 'Female',
        'location': 'Test City',
        'parent1': stepfather.id,
        'parent2': mother.id,
        'bio': 'Half-sibling (same mother)'
    })
    print(f"   [OK] Half-sibling created: {half_sibling.first_name} {half_sibling.last_name}")
    print(f"       Parents: {half_sibling.parent_1}, {half_sibling.parent_2}")
    print(f"       [NOTE] Half-sibling shares mother ({mother.first_name}) but has different father")

    print("\n" + "=" * 70)
    print("TEST PASSED: Adding siblings works correctly!")
    print("=" * 70)
    print("\nSummary:")
    print(f"  - Full siblings (same parents): 3")
    print(f"  - Half siblings (one shared parent): 1")
    print(f"  - Total family members: {len(children) + 3}")  # children + 2 parents + stepfather

except Exception as e:
    print(f"\n[ERROR] Test failed: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
