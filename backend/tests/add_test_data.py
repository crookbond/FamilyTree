#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Add test family data to the database"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService
import random

print("=" * 70)
print("ADDING TEST FAMILY DATA")
print("=" * 70)

service = Neo4jService()

try:
    # Create grandparents (Generation 1)
    print("\nCreating grandparents...")

    grandfather = service.create_person({
        'firstName': 'George',
        'lastName': 'Anderson',
        'birthday': '1945-03-15',
        'birthDate': '1945-03-15',
        'gender': 'Male',
        'location': 'Boston, MA',
        'bio': 'Retired engineer who loves woodworking'
    })
    print(f"[OK] Created: {grandfather.first_name} {grandfather.last_name}")

    grandmother = service.create_person({
        'firstName': 'Margaret',
        'lastName': 'Anderson',
        'birthday': '1947-08-22',
        'birthDate': '1947-08-22',
        'gender': 'Female',
        'location': 'Boston, MA',
        'bio': 'Former teacher and avid gardener'
    })
    print(f"[OK] Created: {grandmother.first_name} {grandmother.last_name}")

    # Create parents (Generation 2)
    print("\nCreating parents...")

    father = service.create_person({
        'firstName': 'David',
        'lastName': 'Anderson',
        'birthday': '1970-05-10',
        'birthDate': '1970-05-10',
        'gender': 'Male',
        'location': 'Seattle, WA',
        'parent1': grandfather.id,
        'parent2': grandmother.id,
        'bio': 'Software architect and marathon runner'
    })
    print(f"[OK] Created: {father.first_name} {father.last_name}")

    mother = service.create_person({
        'firstName': 'Sarah',
        'lastName': 'Anderson',
        'birthday': '1972-11-28',
        'birthDate': '1972-11-28',
        'gender': 'Female',
        'location': 'Seattle, WA',
        'bio': 'Doctor specializing in pediatrics'
    })
    print(f"[OK] Created: {mother.first_name} {mother.last_name}")

    # Create aunt/uncle (Generation 2)
    aunt = service.create_person({
        'firstName': 'Elizabeth',
        'lastName': 'Thompson',
        'birthday': '1973-02-14',
        'birthDate': '1973-02-14',
        'gender': 'Female',
        'location': 'Boston, MA',
        'parent1': grandfather.id,
        'parent2': grandmother.id,
        'bio': 'High school principal'
    })
    print(f"[OK] Created: {aunt.first_name} {aunt.last_name}")

    # Create children (Generation 3)
    print("\nCreating children...")

    child1 = service.create_person({
        'firstName': 'Michael',
        'lastName': 'Anderson',
        'birthday': '1995-07-14',
        'birthDate': '1995-07-14',
        'gender': 'Male',
        'location': 'San Francisco, CA',
        'parent1': father.id,
        'parent2': mother.id,
        'bio': 'College student studying computer science'
    })
    print(f"[OK] Created: {child1.first_name} {child1.last_name}")

    child2 = service.create_person({
        'firstName': 'Emily',
        'lastName': 'Anderson',
        'birthday': '1998-12-03',
        'birthDate': '1998-12-03',
        'gender': 'Female',
        'location': 'Seattle, WA',
        'parent1': father.id,
        'parent2': mother.id,
        'bio': 'Artist and musician'
    })
    print(f"[OK] Created: {child2.first_name} {child2.last_name}")

    child3 = service.create_person({
        'firstName': 'James',
        'lastName': 'Anderson',
        'birthday': '2001-04-21',
        'birthDate': '2001-04-21',
        'gender': 'Male',
        'location': 'Seattle, WA',
        'parent1': father.id,
        'parent2': mother.id,
        'bio': 'High school athlete'
    })
    print(f"[OK] Created: {child3.first_name} {child3.last_name}")

    # Create cousins (Generation 3)
    cousin1 = service.create_person({
        'firstName': 'Sophia',
        'lastName': 'Thompson',
        'birthday': '1997-09-08',
        'birthDate': '1997-09-08',
        'gender': 'Female',
        'location': 'Boston, MA',
        'parent1': aunt.id,
        'bio': 'Medical student'
    })
    print(f"[OK] Created: {cousin1.first_name} {cousin1.last_name}")

    cousin2 = service.create_person({
        'firstName': 'Oliver',
        'lastName': 'Thompson',
        'birthday': '2000-06-18',
        'birthDate': '2000-06-18',
        'gender': 'Male',
        'location': 'Boston, MA',
        'parent1': aunt.id,
        'bio': 'Engineering student'
    })
    print(f"[OK] Created: {cousin2.first_name} {cousin2.last_name}")

    print("\n" + "=" * 70)
    print("TEST DATA CREATED SUCCESSFULLY")
    print("=" * 70)
    print("\nFamily tree summary:")
    print("  - 2 grandparents (George & Margaret Anderson)")
    print("  - 3 parents/aunts/uncles (David, Sarah, Elizabeth)")
    print("  - 5 children/cousins (Michael, Emily, James, Sophia, Oliver)")
    print("\nTotal: 10 people across 3 generations")
    print("\n[OK] You can now view this family tree in the application!")

except Exception as e:
    print(f"\n[ERROR] Error creating test data: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
