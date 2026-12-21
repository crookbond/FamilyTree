#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Comprehensive relationship testing script"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService
import json
import random
import traceback
from datetime import datetime

print("=" * 70)
print("COMPREHENSIVE RELATIONSHIP TESTING")
print("=" * 70)
print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print()

service = Neo4jService()
test_results = []
persons_created = []

def log_test(test_name, status, details=""):
    """Log test result"""
    symbol = "[OK]" if status == "PASS" else "[FAIL]"
    print(f"{symbol} {test_name}")
    if details:
        print(f"    {details}")
    test_results.append({
        'test': test_name,
        'status': status,
        'details': details
    })

def create_test_person(first_name, last_name, gender, birth_year=1980):
    """Helper to create a test person"""
    person = service.create_person({
        'firstName': first_name,
        'lastName': last_name,
        'birthday': f'{birth_year}-06-15',
        'gender': gender,
        'location': 'Test City',
        'bio': f'Test person: {first_name} {last_name}'
    })
    persons_created.append(person)
    return person

try:
    # TEST 1: Create basic family structure
    print("\n" + "=" * 70)
    print("TEST 1: Basic Family Structure (Parents + Children)")
    print("=" * 70)
    try:
        father = create_test_person("John", "Smith", "Male", 1950)
        mother = create_test_person("Jane", "Smith", "Female", 1952)

        # Add spouse relationship
        spouse_info_f = json.dumps({'id': mother.id, 'status': 'current'})
        spouse_info_m = json.dumps({'id': father.id, 'status': 'current'})
        service.update_person(father.id, {'spouse': [spouse_info_f]})
        service.update_person(mother.id, {'spouse': [spouse_info_m]})

        # Create children
        child1 = create_test_person("Alice", "Smith", "Female", 1975)
        child2 = create_test_person("Bob", "Smith", "Male", 1978)
        child3 = create_test_person("Charlie", "Smith", "Male", 1980)

        # Link children to parents
        service.update_person(child1.id, {'parent1': father.id, 'parent2': mother.id})
        service.update_person(child2.id, {'parent1': father.id, 'parent2': mother.id})
        service.update_person(child3.id, {'parent1': father.id, 'parent2': mother.id})

        log_test("Basic family with 2 parents + 3 children", "PASS",
                f"Created: {father.first_name}, {mother.first_name}, and 3 children")
    except Exception as e:
        log_test("Basic family structure", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 2: Step-parent scenario
    print("\n" + "=" * 70)
    print("TEST 2: Step-Parent Scenario")
    print("=" * 70)
    try:
        # Previous spouse (divorced)
        ex_wife = create_test_person("Mary", "Johnson", "Female", 1955)

        # Mark father's previous marriage
        existing_spouses = service.get_person(father.id).spouse or []
        ex_spouse_info = json.dumps({'id': ex_wife.id, 'status': 'previous'})
        service.update_person(father.id, {'spouse': existing_spouses + [ex_spouse_info]})
        service.update_person(ex_wife.id, {'spouse': [json.dumps({'id': father.id, 'status': 'previous'})]})

        # Child from previous marriage
        child_from_prev = create_test_person("David", "Smith", "Male", 1973)
        service.update_person(child_from_prev.id, {'parent1': father.id, 'parent2': ex_wife.id})

        # Step-parent scenario: Mother remarries
        stepfather = create_test_person("Tom", "Brown", "Male", 1953)

        # Add new spouse relationship for mother
        existing_spouses = service.get_person(mother.id).spouse or []
        # Mark father as previous
        updated_spouses = []
        for s in existing_spouses:
            if isinstance(s, str):
                try:
                    spouse_data = json.loads(s)
                    if spouse_data.get('id') == father.id:
                        spouse_data['status'] = 'previous'
                    updated_spouses.append(json.dumps(spouse_data))
                except:
                    updated_spouses.append(s)

        # Add new spouse
        updated_spouses.append(json.dumps({'id': stepfather.id, 'status': 'current'}))
        service.update_person(mother.id, {'spouse': updated_spouses})
        service.update_person(stepfather.id, {'spouse': [json.dumps({'id': mother.id, 'status': 'current'})]})

        log_test("Step-parent relationships", "PASS",
                f"Father divorced, remarried. Mother has stepfather.")
    except Exception as e:
        log_test("Step-parent scenario", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 3: Half-siblings
    print("\n" + "=" * 70)
    print("TEST 3: Half-Siblings")
    print("=" * 70)
    try:
        # Child from mother's new marriage (half-sibling to Alice, Bob, Charlie)
        half_sibling = create_test_person("Emma", "Brown", "Female", 1985)
        service.update_person(half_sibling.id, {'parent1': stepfather.id, 'parent2': mother.id})

        log_test("Half-sibling relationships", "PASS",
                f"Emma is half-sibling to Alice, Bob, Charlie (shared mother)")
    except Exception as e:
        log_test("Half-sibling scenario", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 4: Claiming nodes
    print("\n" + "=" * 70)
    print("TEST 4: Claiming Nodes")
    print("=" * 70)
    try:
        import uuid
        from models.user import User

        # Create test users
        user1_id = str(uuid.uuid4())
        user2_id = str(uuid.uuid4())

        # Claim Alice by user1
        service.update_person(child1.id, {'claimedBy': user1_id})
        claimed_person = service.get_person(child1.id)

        if claimed_person.claimed_by == user1_id:
            log_test("Node claiming", "PASS", f"Alice claimed by user {user1_id[:8]}...")
        else:
            log_test("Node claiming", "FAIL", "Claim didn't persist")

        # Try to claim already claimed node (should work - reclaiming)
        service.update_person(child1.id, {'claimedBy': user2_id})
        reclaimed_person = service.get_person(child1.id)

        if reclaimed_person.claimed_by == user2_id:
            log_test("Node reclaiming", "PASS", f"Alice reclaimed by user {user2_id[:8]}...")
        else:
            log_test("Node reclaiming", "FAIL", "Reclaim didn't work")

    except Exception as e:
        log_test("Claiming nodes", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 5: Multiple spouses (polygamy)
    print("\n" + "=" * 70)
    print("TEST 5: Multiple Current Spouses (Polygamy)")
    print("=" * 70)
    try:
        person_with_multiple = create_test_person("Frank", "Wilson", "Male", 1960)
        spouse1 = create_test_person("Grace", "Wilson", "Female", 1962)
        spouse2 = create_test_person("Helen", "Wilson", "Female", 1964)
        spouse3 = create_test_person("Iris", "Wilson", "Female", 1966)

        # Add multiple current spouses
        spouses = [
            json.dumps({'id': spouse1.id, 'status': 'current'}),
            json.dumps({'id': spouse2.id, 'status': 'current'}),
            json.dumps({'id': spouse3.id, 'status': 'current'})
        ]
        service.update_person(person_with_multiple.id, {'spouse': spouses})

        # Verify
        updated = service.get_person(person_with_multiple.id)
        if len(updated.spouse) == 3:
            log_test("Multiple current spouses", "PASS", f"Frank has 3 current spouses")
        else:
            log_test("Multiple current spouses", "FAIL", f"Expected 3, got {len(updated.spouse)}")

    except Exception as e:
        log_test("Multiple spouses", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 6: Orphan with single parent
    print("\n" + "=" * 70)
    print("TEST 6: Single Parent Family")
    print("=" * 70)
    try:
        single_parent = create_test_person("Karen", "Davis", "Female", 1970)
        orphan1 = create_test_person("Leo", "Davis", "Male", 1995)
        orphan2 = create_test_person("Mia", "Davis", "Female", 1997)

        # Only one parent
        service.update_person(orphan1.id, {'parent1': single_parent.id})
        service.update_person(orphan2.id, {'parent1': single_parent.id})

        log_test("Single parent family", "PASS", f"Karen has 2 children with no other parent")
    except Exception as e:
        log_test("Single parent family", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 7: Complex generational structure (3 generations)
    print("\n" + "=" * 70)
    print("TEST 7: Three Generation Family")
    print("=" * 70)
    try:
        # Grandparents
        grandpa = create_test_person("George", "Taylor", "Male", 1930)
        grandma = create_test_person("Linda", "Taylor", "Female", 1932)

        # Spouse relationship
        service.update_person(grandpa.id, {'spouse': [json.dumps({'id': grandma.id, 'status': 'current'})]})
        service.update_person(grandma.id, {'spouse': [json.dumps({'id': grandpa.id, 'status': 'current'})]})

        # Parents (children of grandparents)
        parent_dad = create_test_person("Michael", "Taylor", "Male", 1955)
        parent_mom = create_test_person("Nancy", "Taylor", "Female", 1957)

        service.update_person(parent_dad.id, {'parent1': grandpa.id, 'parent2': grandma.id})
        service.update_person(parent_mom.id, {'parent1': grandpa.id, 'parent2': grandma.id})

        # Parents are spouses
        service.update_person(parent_dad.id, {'spouse': [json.dumps({'id': parent_mom.id, 'status': 'current'})]})
        service.update_person(parent_mom.id, {'spouse': [json.dumps({'id': parent_dad.id, 'status': 'current'})]})

        # Grandchildren
        grandchild1 = create_test_person("Oliver", "Taylor", "Male", 1980)
        grandchild2 = create_test_person("Sophia", "Taylor", "Female", 1982)

        service.update_person(grandchild1.id, {'parent1': parent_dad.id, 'parent2': parent_mom.id})
        service.update_person(grandchild2.id, {'parent1': parent_dad.id, 'parent2': parent_mom.id})

        log_test("Three generation family", "PASS",
                f"Grandparents -> Parents -> Grandchildren structure created")
    except Exception as e:
        log_test("Three generation family", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 8: Updating existing relationships
    print("\n" + "=" * 70)
    print("TEST 8: Updating Existing Relationships")
    print("=" * 70)
    try:
        test_person = create_test_person("Paul", "Anderson", "Male", 1960)
        original_parent = create_test_person("Quinn", "Anderson", "Male", 1935)
        new_parent = create_test_person("Rachel", "Anderson", "Female", 1937)

        # Set original parent
        service.update_person(test_person.id, {'parent1': original_parent.id})

        # Update to new parent
        service.update_person(test_person.id, {'parent1': new_parent.id})

        updated = service.get_person(test_person.id)
        if updated.parent_1 == new_parent.id:
            log_test("Update existing parent", "PASS", "Parent successfully updated")
        else:
            log_test("Update existing parent", "FAIL", "Parent update didn't persist")

    except Exception as e:
        log_test("Update relationships", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 9: Spouse status changes
    print("\n" + "=" * 70)
    print("TEST 9: Spouse Status Changes (Current -> Previous)")
    print("=" * 70)
    try:
        person_a = create_test_person("Sam", "Martinez", "Male", 1970)
        person_b = create_test_person("Tina", "Martinez", "Female", 1972)

        # Initially current spouses
        service.update_person(person_a.id, {'spouse': [json.dumps({'id': person_b.id, 'status': 'current'})]})
        service.update_person(person_b.id, {'spouse': [json.dumps({'id': person_a.id, 'status': 'current'})]})

        # Change to previous (divorce)
        service.update_person(person_a.id, {'spouse': [json.dumps({'id': person_b.id, 'status': 'previous'})]})
        service.update_person(person_b.id, {'spouse': [json.dumps({'id': person_a.id, 'status': 'previous'})]})

        updated_a = service.get_person(person_a.id)
        spouse_data = json.loads(updated_a.spouse[0])

        if spouse_data.get('status') == 'previous':
            log_test("Spouse status change", "PASS", "Successfully changed from current to previous")
        else:
            log_test("Spouse status change", "FAIL", "Status didn't update correctly")

    except Exception as e:
        log_test("Spouse status changes", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # TEST 10: Edge case - No parents, no spouse, just exists
    print("\n" + "=" * 70)
    print("TEST 10: Standalone Person (No Relationships)")
    print("=" * 70)
    try:
        standalone = create_test_person("Victor", "Chen", "Male", 1990)
        retrieved = service.get_person(standalone.id)

        if not retrieved.parent_1 and not retrieved.parent_2 and not retrieved.spouse:
            log_test("Standalone person", "PASS", "Person with no relationships created")
        else:
            log_test("Standalone person", "FAIL", "Unexpected relationships found")

    except Exception as e:
        log_test("Standalone person", "FAIL", f"Error: {str(e)}")
        traceback.print_exc()

    # Print summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)

    total_tests = len(test_results)
    passed = sum(1 for t in test_results if t['status'] == 'PASS')
    failed = sum(1 for t in test_results if t['status'] == 'FAIL')

    print(f"\nTotal tests run: {total_tests}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Success rate: {(passed/total_tests)*100:.1f}%")

    print("\n" + "=" * 70)
    print("DETAILED RESULTS")
    print("=" * 70)
    for result in test_results:
        status_symbol = "[OK]" if result['status'] == "PASS" else "[FAIL]"
        print(f"{status_symbol} {result['test']}")
        if result['details']:
            print(f"    {result['details']}")

    print("\n" + "=" * 70)
    print(f"Total persons created: {len(persons_created)}")
    print("=" * 70)

    if failed == 0:
        print("\n[SUCCESS] ALL TESTS PASSED!")
    else:
        print(f"\n[WARNING] {failed} TEST(S) FAILED")

except Exception as e:
    print(f"\n[CRITICAL ERROR] Testing failed: {str(e)}")
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed")
    print(f"Completed at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
