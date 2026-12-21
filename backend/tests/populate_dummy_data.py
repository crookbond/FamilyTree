#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Populate database with 100 nodes of dummy data"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService
import random
import json

print("=" * 70)
print("POPULATING DATABASE WITH 100 DUMMY NODES")
print("=" * 70)

# Lists for generating random names
first_names_male = [
    'James', 'John', 'Robert', 'Michael', 'William', 'David', 'Richard', 'Joseph',
    'Thomas', 'Charles', 'Christopher', 'Daniel', 'Matthew', 'Anthony', 'Donald',
    'Mark', 'Paul', 'Steven', 'Andrew', 'Kenneth', 'Joshua', 'Kevin', 'Brian',
    'George', 'Edward', 'Ronald', 'Timothy', 'Jason', 'Jeffrey', 'Ryan'
]

first_names_female = [
    'Mary', 'Patricia', 'Jennifer', 'Linda', 'Barbara', 'Elizabeth', 'Susan',
    'Jessica', 'Sarah', 'Karen', 'Nancy', 'Lisa', 'Betty', 'Margaret', 'Sandra',
    'Ashley', 'Dorothy', 'Kimberly', 'Emily', 'Donna', 'Michelle', 'Carol',
    'Amanda', 'Melissa', 'Deborah', 'Stephanie', 'Rebecca', 'Laura', 'Sharon', 'Cynthia'
]

last_names = [
    'Smith', 'Johnson', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller', 'Davis',
    'Rodriguez', 'Martinez', 'Hernandez', 'Lopez', 'Gonzalez', 'Wilson', 'Anderson',
    'Thomas', 'Taylor', 'Moore', 'Jackson', 'Martin', 'Lee', 'Perez', 'Thompson',
    'White', 'Harris', 'Sanchez', 'Clark', 'Ramirez', 'Lewis', 'Robinson', 'Walker',
    'Young', 'Allen', 'King', 'Wright', 'Scott', 'Torres', 'Nguyen', 'Hill', 'Flores'
]

locations = [
    'New York, NY', 'Los Angeles, CA', 'Chicago, IL', 'Houston, TX', 'Phoenix, AZ',
    'Philadelphia, PA', 'San Antonio, TX', 'San Diego, CA', 'Dallas, TX', 'San Jose, CA',
    'Austin, TX', 'Jacksonville, FL', 'Fort Worth, TX', 'Columbus, OH', 'Charlotte, NC',
    'San Francisco, CA', 'Indianapolis, IN', 'Seattle, WA', 'Denver, CO', 'Boston, MA',
    'Portland, OR', 'Miami, FL', 'Atlanta, GA', 'Detroit, MI', 'Minneapolis, MN'
]

bios = [
    'Works in technology sector',
    'Teacher at local school',
    'Retired engineer',
    'Business owner',
    'Healthcare professional',
    'Artist and painter',
    'Software developer',
    'Sales manager',
    'Writer and journalist',
    'Chef and restaurant owner',
    'Lawyer',
    'Architect',
    'Musician',
    'Accountant',
    'Police officer',
    'Firefighter',
    'Nurse',
    'Construction worker',
    'Real estate agent',
    'Photographer',
]

service = Neo4jService()
created_persons = []

try:
    print("\nCreating 100 people...")

    # Create 100 people
    for i in range(100):
        gender = random.choice(['Male', 'Female'])
        first_name = random.choice(first_names_male if gender == 'Male' else first_names_female)
        last_name = random.choice(last_names)

        # Random birth year between 1920 and 2020
        birth_year = random.randint(1920, 2020)
        birth_month = random.randint(1, 12)
        birth_day = random.randint(1, 28)
        birthday = f"{birth_year}-{birth_month:02d}-{birth_day:02d}"

        person_data = {
            'firstName': first_name,
            'lastName': last_name,
            'birthday': birthday,
            'birthDate': birthday,
            'gender': gender,
            'location': random.choice(locations),
            'bio': random.choice(bios),
        }

        person = service.create_person(person_data)
        created_persons.append(person)

        if (i + 1) % 10 == 0:
            print(f"   Created {i + 1}/100 people...")

    print(f"\n[OK] Created all 100 people!")

    # Now create some family relationships
    print("\nCreating family relationships...")

    # Strategy:
    # - ALL 100 people will be connected (no orphan nodes)
    # - Mix of various family structures

    num_connected = 100
    connected_persons = created_persons  # Use all people

    # Create family groups
    family_groups = []

    # Group 1: Large family with grandparents, parents, and children
    print("\n  Creating large family (3 generations)...")
    if len(connected_persons) >= 7:
        # Grandparents
        grandfather = connected_persons[0]
        grandmother = connected_persons[1]

        # Parents (children of grandparents)
        father = connected_persons[2]
        mother = connected_persons[3]
        service.update_person(father.id, {'parent1': grandfather.id, 'parent2': grandmother.id})
        service.update_person(mother.id, {'parent1': grandfather.id, 'parent2': grandmother.id})

        # Add spouse relationship between father and mother
        spouse_info_f = json.dumps({'id': mother.id, 'status': 'current'})
        spouse_info_m = json.dumps({'id': father.id, 'status': 'current'})
        service.update_person(father.id, {'spouse': [spouse_info_f]})
        service.update_person(mother.id, {'spouse': [spouse_info_m]})

        # Children (grandchildren of grandparents)
        for i in range(4, 7):
            if i < len(connected_persons):
                child = connected_persons[i]
                service.update_person(child.id, {'parent1': father.id, 'parent2': mother.id})

        print(f"     [OK] Family 1: {grandfather.first_name} & {grandmother.first_name} (grandparents)")
        print(f"          -> {father.first_name} & {mother.first_name} (parents/spouses)")
        print(f"          -> 3 children")
        family_groups.append(list(range(0, 7)))

    # Group 2: Medium family with parents and children
    print("\n  Creating medium family (2 generations)...")
    if len(connected_persons) >= 12:
        parent1 = connected_persons[7]
        parent2 = connected_persons[8]

        # Add spouse relationship
        spouse_info_1 = json.dumps({'id': parent2.id, 'status': 'current'})
        spouse_info_2 = json.dumps({'id': parent1.id, 'status': 'current'})
        service.update_person(parent1.id, {'spouse': [spouse_info_1]})
        service.update_person(parent2.id, {'spouse': [spouse_info_2]})

        # Children
        for i in range(9, 12):
            if i < len(connected_persons):
                child = connected_persons[i]
                service.update_person(child.id, {'parent1': parent1.id, 'parent2': parent2.id})

        print(f"     [OK] Family 2: {parent1.first_name} & {parent2.first_name} (parents/spouses)")
        print(f"          -> 3 children")
        family_groups.append(list(range(7, 12)))

    # Group 3: Small family with single parent
    print("\n  Creating small family (single parent)...")
    if len(connected_persons) >= 15:
        parent = connected_persons[12]
        child1 = connected_persons[13]
        child2 = connected_persons[14]

        service.update_person(child1.id, {'parent1': parent.id})
        service.update_person(child2.id, {'parent1': parent.id})

        print(f"     [OK] Family 3: {parent.first_name} (single parent)")
        print(f"          -> 2 children")
        family_groups.append(list(range(12, 15)))

    # Group 4: Divorced family (previous spouse)
    print("\n  Creating divorced family...")
    if len(connected_persons) >= 19:
        ex_spouse1 = connected_persons[15]
        ex_spouse2 = connected_persons[16]

        # Add previous spouse relationship
        spouse_info_1 = json.dumps({'id': ex_spouse2.id, 'status': 'previous'})
        spouse_info_2 = json.dumps({'id': ex_spouse1.id, 'status': 'previous'})
        service.update_person(ex_spouse1.id, {'spouse': [spouse_info_1]})
        service.update_person(ex_spouse2.id, {'spouse': [spouse_info_2]})

        # Children from previous marriage
        for i in range(17, 19):
            if i < len(connected_persons):
                child = connected_persons[i]
                service.update_person(child.id, {'parent1': ex_spouse1.id, 'parent2': ex_spouse2.id})

        print(f"     [OK] Family 4: {ex_spouse1.first_name} & {ex_spouse2.first_name} (divorced)")
        print(f"          -> 2 children")
        family_groups.append(list(range(15, 19)))

    # Group 5: Siblings without parents (orphans)
    print("\n  Creating sibling group (no parents)...")
    if len(connected_persons) >= 23:
        # Create a shared parent just for the relationship
        shared_parent = connected_persons[19]

        for i in range(20, 23):
            if i < len(connected_persons):
                sibling = connected_persons[i]
                service.update_person(sibling.id, {'parent1': shared_parent.id})

        print(f"     [OK] Family 5: {shared_parent.first_name} with 3 children")
        family_groups.append(list(range(19, 23)))

    # Group 6-8: Additional small families
    index = 23
    for fam_num in range(6, 9):
        if index + 4 < len(connected_persons):
            print(f"\n  Creating family {fam_num}...")
            p1 = connected_persons[index]
            p2 = connected_persons[index + 1]

            # Spouses
            spouse_info_1 = json.dumps({'id': p2.id, 'status': 'current'})
            spouse_info_2 = json.dumps({'id': p1.id, 'status': 'current'})
            service.update_person(p1.id, {'spouse': [spouse_info_1]})
            service.update_person(p2.id, {'spouse': [spouse_info_2]})

            # Children
            c1 = connected_persons[index + 2]
            c2 = connected_persons[index + 3]
            service.update_person(c1.id, {'parent1': p1.id, 'parent2': p2.id})
            service.update_person(c2.id, {'parent1': p1.id, 'parent2': p2.id})

            print(f"     [OK] Family {fam_num}: {p1.first_name} & {p2.first_name} with 2 children")
            family_groups.append(list(range(index, index + 4)))
            index += 4

    # Continue creating families to cover all 100 people
    fam_num = 9
    print("\n  Creating additional families to connect everyone...")
    while index + 3 < len(connected_persons):
        # Create families of 4 (2 parents + 2 children)
        if index + 3 < len(connected_persons):
            p1 = connected_persons[index]
            p2 = connected_persons[index + 1]

            # Spouses
            spouse_info_1 = json.dumps({'id': p2.id, 'status': 'current'})
            spouse_info_2 = json.dumps({'id': p1.id, 'status': 'current'})
            service.update_person(p1.id, {'spouse': [spouse_info_1]})
            service.update_person(p2.id, {'spouse': [spouse_info_2]})

            # Children
            c1 = connected_persons[index + 2]
            c2 = connected_persons[index + 3]
            service.update_person(c1.id, {'parent1': p1.id, 'parent2': p2.id})
            service.update_person(c2.id, {'parent1': p1.id, 'parent2': p2.id})

            print(f"     [OK] Family {fam_num}: {p1.first_name} & {p2.first_name} with 2 children")
            family_groups.append(list(range(index, index + 4)))
            index += 4
            fam_num += 1

        # If we're close to the end and have leftovers, create smaller groups
        if index + 3 >= len(connected_persons):
            break

    # Handle any remaining people
    print("\n  Connecting remaining people...")
    remaining = [p for i, p in enumerate(connected_persons) if i >= index]

    if len(remaining) >= 4:
        # Create sibling group with shared parent
        parent = remaining[0]
        for i in range(1, len(remaining)):
            sibling = remaining[i]
            service.update_person(sibling.id, {'parent1': parent.id})
        print(f"     [OK] Final sibling group: {parent.first_name} with {len(remaining)-1} children")
    elif len(remaining) == 3:
        # 1 parent + 2 children
        parent = remaining[0]
        service.update_person(remaining[1].id, {'parent1': parent.id})
        service.update_person(remaining[2].id, {'parent1': parent.id})
        print(f"     [OK] Final group: {parent.first_name} with 2 children")
    elif len(remaining) == 2:
        # Make them spouses
        spouse_info_1 = json.dumps({'id': remaining[1].id, 'status': 'current'})
        spouse_info_2 = json.dumps({'id': remaining[0].id, 'status': 'current'})
        service.update_person(remaining[0].id, {'spouse': [spouse_info_1]})
        service.update_person(remaining[1].id, {'spouse': [spouse_info_2]})
        print(f"     [OK] Final couple: {remaining[0].first_name} & {remaining[1].first_name} (spouses)")
    elif len(remaining) == 1:
        # Connect to an existing person as spouse or child
        existing = connected_persons[0]
        service.update_person(remaining[0].id, {'parent1': existing.id})
        print(f"     [OK] Connected {remaining[0].first_name} to {existing.first_name}")

    print("\n" + "=" * 70)
    print("DATABASE POPULATION COMPLETE")
    print("=" * 70)
    print(f"\nSummary:")
    print(f"  Total people created: {len(created_persons)}")
    print(f"  All people connected: {num_connected} ({(num_connected/100)*100:.0f}%)")
    print(f"  Standalone (no connections): 0 (0%)")
    print(f"  Family groups created: {len(family_groups)}+")
    print(f"\n  Relationship types:")
    print(f"    - Parent-child relationships")
    print(f"    - Spouse relationships (current and previous)")
    print(f"    - Sibling relationships")
    print(f"    - Multi-generational families")
    print(f"\n[OK] Database ready for testing!")
    print(f"[OK] No orphan nodes - all people are connected!")

except Exception as e:
    print(f"\n[ERROR] Failed to populate database: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print("\n[OK] Database connection closed\n")
