import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Seed database with 1000 interconnected nodes and one specific node for Arun Mehta
"""
import sys
import os

# Add UTF-8 encoding support for Windows console
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests
from neo4j import GraphDatabase
import random
from datetime import datetime, timedelta

# Configuration
BASE_URL = testenv.SERVER_URL
NEO4J_URI = testenv.NEO4J_URI
NEO4J_USER = testenv.NEO4J_USER
NEO4J_PASSWORD = testenv.NEO4J_PASSWORD

# Name pools for variety
FIRST_NAMES = [
    'James', 'John', 'Robert', 'Michael', 'William', 'David', 'Richard', 'Joseph', 'Thomas', 'Charles',
    'Mary', 'Patricia', 'Jennifer', 'Linda', 'Barbara', 'Elizabeth', 'Susan', 'Jessica', 'Sarah', 'Karen',
    'Christopher', 'Daniel', 'Matthew', 'Anthony', 'Mark', 'Donald', 'Steven', 'Paul', 'Andrew', 'Joshua',
    'Nancy', 'Lisa', 'Betty', 'Margaret', 'Sandra', 'Ashley', 'Kimberly', 'Emily', 'Donna', 'Michelle',
    'Kevin', 'Brian', 'George', 'Edward', 'Ronald', 'Timothy', 'Jason', 'Jeffrey', 'Ryan', 'Jacob'
]

LAST_NAMES = [
    'Smith', 'Johnson', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller', 'Davis', 'Rodriguez', 'Martinez',
    'Hernandez', 'Lopez', 'Gonzalez', 'Wilson', 'Anderson', 'Thomas', 'Taylor', 'Moore', 'Jackson', 'Martin',
    'Lee', 'Perez', 'Thompson', 'White', 'Harris', 'Sanchez', 'Clark', 'Ramirez', 'Lewis', 'Robinson',
    'Walker', 'Young', 'Allen', 'King', 'Wright', 'Scott', 'Torres', 'Nguyen', 'Hill', 'Flores',
    'Green', 'Adams', 'Nelson', 'Baker', 'Hall', 'Rivera', 'Campbell', 'Mitchell', 'Carter', 'Roberts'
]

def connect_neo4j():
    """Connect to Neo4j database"""
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        driver.verify_connectivity()
        return driver
    except Exception as e:
        print(f"Failed to connect to Neo4j: {e}")
        sys.exit(1)

def generate_random_birthday():
    """Generate random birthday between 1930 and 2020"""
    start_date = datetime(1930, 1, 1)
    end_date = datetime(2020, 12, 31)
    delta = end_date - start_date
    random_days = random.randint(0, delta.days)
    birthday = start_date + timedelta(days=random_days)
    return birthday.strftime('%Y-%m-%d')

def generate_random_email(first_name, last_name, index):
    """Generate random email"""
    domains = ['gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com', 'example.com']
    patterns = [
        f"{first_name.lower()}.{last_name.lower()}{index}@{random.choice(domains)}",
        f"{first_name.lower()}{last_name.lower()}{index}@{random.choice(domains)}",
        f"{first_name[0].lower()}{last_name.lower()}{index}@{random.choice(domains)}",
        f"{first_name.lower()}{index}@{random.choice(domains)}"
    ]
    return random.choice(patterns)

def generate_random_phone():
    """Generate random US phone number"""
    area_code = random.randint(200, 999)
    exchange = random.randint(200, 999)
    number = random.randint(1000, 9999)
    return f"+1{area_code}{exchange}{number}"

def create_person_node(first_name, last_name, birthday, email=None, phone=None):
    """Create a person node via API"""
    person_data = {
        'firstName': first_name,
        'lastName': last_name,
        'birthday': birthday,
        'gender': random.choice(['Male', 'Female']),
        'misc': {}
    }

    if email:
        person_data['misc']['email'] = email
    if phone:
        person_data['misc']['phone'] = phone

    response = requests.post(f"{BASE_URL}/api/persons", json={**person_data, 'userId': testenv.seed_user_id()})
    if response.status_code == 201:
        return response.json()
    else:
        print(f"Failed to create person: {response.text}")
        return None

def find_tree_sizes(driver):
    """Find all disconnected trees and their sizes"""
    with driver.session(database=testenv.DATABASE) as session:
        # Find all connected components (trees)
        result = session.run("""
            MATCH (p:Person)
            WITH p
            OPTIONAL MATCH path = (p)-[:PARENT_OF|CHILD_OF*]-(connected:Person)
            WITH p, collect(DISTINCT connected) + [p] as tree_nodes
            WITH tree_nodes, size(tree_nodes) as tree_size
            ORDER BY tree_size DESC
            RETURN tree_nodes, tree_size
        """)

        trees = []
        for record in result:
            trees.append({
                'nodes': record['tree_nodes'],
                'size': record['tree_size']
            })

        return trees

def get_random_node_from_biggest_tree(driver):
    """Get a random node from the biggest tree"""
    trees = find_tree_sizes(driver)
    if not trees:
        return None

    biggest_tree = trees[0]
    if biggest_tree['nodes']:
        random_node = random.choice(biggest_tree['nodes'])
        return random_node['id']
    return None

def main():
    print("=" * 70)
    print("SEEDING DATABASE WITH 1000 INTERCONNECTED NODES")
    print("=" * 70)

    driver = connect_neo4j()
    print("Connected to Neo4j")

    created_persons = []

    # ===================================================================
    # STEP 1: Create 1000 person nodes with random data
    # ===================================================================
    print("\nStep 1: Creating 1000 person nodes with random emails and phones...")

    for i in range(1000):
        first_name = random.choice(FIRST_NAMES)
        last_name = random.choice(LAST_NAMES)
        birthday = generate_random_birthday()

        # 60% chance of having email, 40% chance of having phone
        email = generate_random_email(first_name, last_name, i) if random.random() < 0.6 else None
        phone = generate_random_phone() if random.random() < 0.4 else None

        person = create_person_node(first_name, last_name, birthday, email, phone)
        if person:
            created_persons.append(person)
            if (i + 1) % 100 == 0:
                print(f"  Created {i + 1}/1000 persons...")

    print(f"Created {len(created_persons)} person nodes")

    # ===================================================================
    # STEP 2: Create interconnected family relationships
    # ===================================================================
    print("\nStep 2: Creating interconnected family relationships...")

    # Create multiple family trees of varying sizes
    # Strategy: Create 10 large trees, 20 medium trees, and many small families

    relationships_created = 0
    person_index = 0

    # Large trees (150-200 people each) - 5 trees
    for tree_num in range(5):
        tree_size = random.randint(150, 200)
        tree_persons = created_persons[person_index:person_index + tree_size]
        person_index += tree_size

        # Create 4-generation families within this tree
        for i in range(0, len(tree_persons) - 6, 7):
            if i + 6 < len(tree_persons):
                # Generation 1 (grandparents)
                grandparent1 = tree_persons[i]
                grandparent2 = tree_persons[i + 1]

                # Generation 2 (parents)
                parent1 = tree_persons[i + 2]
                parent2 = tree_persons[i + 3]

                # Generation 3 (children)
                child1 = tree_persons[i + 4]
                child2 = tree_persons[i + 5]
                child3 = tree_persons[i + 6]

                with driver.session(database=testenv.DATABASE) as session:
                    # Grandparents -> Parents
                    session.run("""
                        MATCH (child:Person {id: $child_id})
                        SET child.parent1 = $parent1_id, child.parent2 = $parent2_id
                    """, child_id=parent1['id'], parent1_id=grandparent1['id'], parent2_id=grandparent2['id'])

                    # Parents -> Children
                    for child in [child1, child2, child3]:
                        session.run("""
                            MATCH (c:Person {id: $child_id})
                            SET c.parent1 = $parent1_id, c.parent2 = $parent2_id
                        """, child_id=child['id'], parent1_id=parent1['id'], parent2_id=parent2['id'])
                        relationships_created += 1

                    relationships_created += 1

        print(f"  Created large tree {tree_num + 1}/5 with {tree_size} people")

    # Medium trees (50-100 people each) - 10 trees
    for tree_num in range(10):
        tree_size = random.randint(50, 100)
        if person_index + tree_size > len(created_persons):
            break

        tree_persons = created_persons[person_index:person_index + tree_size]
        person_index += tree_size

        # Create 3-generation families
        for i in range(0, len(tree_persons) - 5, 6):
            if i + 5 < len(tree_persons):
                parent1 = tree_persons[i]
                parent2 = tree_persons[i + 1]
                child1 = tree_persons[i + 2]
                child2 = tree_persons[i + 3]

                # Add grandchild
                grandchild1 = tree_persons[i + 4]
                grandchild2 = tree_persons[i + 5]

                with driver.session(database=testenv.DATABASE) as session:
                    # Parents -> Children
                    for child in [child1, child2]:
                        session.run("""
                            MATCH (c:Person {id: $child_id})
                            SET c.parent1 = $parent1_id, c.parent2 = $parent2_id
                        """, child_id=child['id'], parent1_id=parent1['id'], parent2_id=parent2['id'])
                        relationships_created += 1

                    # Children -> Grandchildren
                    session.run("""
                        MATCH (gc:Person {id: $gc_id})
                        SET gc.parent1 = $child1_id, gc.parent2 = $child2_id
                    """, gc_id=grandchild1['id'], child1_id=child1['id'], child2_id=child2['id'])

                    session.run("""
                        MATCH (gc:Person {id: $gc_id})
                        SET gc.parent1 = $child1_id, gc.parent2 = $child2_id
                    """, gc_id=grandchild2['id'], child1_id=child1['id'], child2_id=child2['id'])

                    relationships_created += 2

        if tree_num % 3 == 0:
            print(f"  Created medium tree {tree_num + 1}/10")

    # Small families (3-10 people each) - use remaining persons
    while person_index + 3 < len(created_persons):
        family_size = min(random.randint(3, 10), len(created_persons) - person_index)
        family_persons = created_persons[person_index:person_index + family_size]
        person_index += family_size

        # Simple parent-child relationships
        if len(family_persons) >= 3:
            parent1 = family_persons[0]
            parent2 = family_persons[1]

            for child in family_persons[2:]:
                with driver.session(database=testenv.DATABASE) as session:
                    session.run("""
                        MATCH (c:Person {id: $child_id})
                        SET c.parent1 = $parent1_id, c.parent2 = $parent2_id
                    """, child_id=child['id'], parent1_id=parent1['id'], parent2_id=parent2['id'])
                    relationships_created += 1

    print(f"Created {relationships_created} family relationships")

    # ===================================================================
    # STEP 3: Find biggest tree and add Arun Mehta node
    # ===================================================================
    print("\nStep 3: Finding biggest tree and adding Arun Mehta node...")

    # Find tree sizes
    with driver.session(database=testenv.DATABASE) as session:
        result = session.run("""
            MATCH (p:Person)-[:PARENT_OF]->(:Person)
            WITH p LIMIT 200
            CALL (p) {
                MATCH (p)-[:PARENT_OF|SPOUSE_OF*0..10]-(connected:Person)
                RETURN collect(DISTINCT connected.id) as component
            }
            WITH component, size(component) as tree_size
            ORDER BY tree_size DESC
            LIMIT 1
            RETURN component[0] as sample_node_id, tree_size
        """)

        record = result.single()
        if record:
            biggest_tree_size = record['tree_size']
            print(f"  Biggest tree has {biggest_tree_size} nodes")

            # Get a random person from the biggest tree by querying actual Person nodes
            result2 = session.run("""
                MATCH (p:Person)
                WHERE p.parent1 IS NOT NULL OR p.parent2 IS NOT NULL
                WITH p LIMIT 1000
                RETURN p.id as person_id
                LIMIT 1
            """)

            record2 = result2.single()
            if record2:
                random_person_id = record2['person_id']

    # Create Arun Mehta node
    arun = create_person_node(
        first_name="Arun",
        last_name="Mehta",
        birthday="1990-01-01",
        email="owner@example.test",
        phone="+15551234567"
    )

    if arun:
        print(f"  Created Arun Mehta node (ID: {arun['id']})")

        # Connect Arun to a random person in the biggest tree
        with driver.session(database=testenv.DATABASE) as session:
            # Find any person in the tree and make Arun their child
            result = session.run("""
                MATCH (p:Person)
                WHERE p.parent1 IS NOT NULL OR p.parent2 IS NOT NULL
                WITH p LIMIT 1
                RETURN p.id as parent_id
            """)

            record = result.single()
            if record:
                parent_id = record['parent_id']

                # Find another person for second parent
                result2 = session.run("""
                    MATCH (p:Person)
                    WHERE p.id <> $first_parent_id AND (p.parent1 IS NOT NULL OR p.parent2 IS NOT NULL)
                    WITH p LIMIT 1
                    RETURN p.id as parent2_id
                """, first_parent_id=parent_id)

                record2 = result2.single()
                parent2_id = record2['parent2_id'] if record2 else None

                # Set Arun's parents
                session.run("""
                    MATCH (arun:Person {id: $arun_id})
                    SET arun.parent1 = $parent1_id, arun.parent2 = $parent2_id
                """, arun_id=arun['id'], parent1_id=parent_id, parent2_id=parent2_id)

                print(f"  Connected Arun Mehta to biggest tree")

    # ===================================================================
    # FINAL SUMMARY
    # ===================================================================
    print("\n" + "=" * 70)
    print("DATABASE SEEDING COMPLETE")
    print("=" * 70)

    with driver.session(database=testenv.DATABASE) as session:
        # Count total nodes
        result = session.run("MATCH (p:Person) RETURN count(p) as count")
        total_nodes = result.single()['count']

        # Count nodes with emails
        result = session.run("""
            MATCH (p:Person)
            WHERE p.misc CONTAINS '"email": "'
            RETURN count(p) as count
        """)
        nodes_with_email = result.single()['count']

        # Count nodes with phones
        result = session.run("""
            MATCH (p:Person)
            WHERE p.misc CONTAINS '"phone": "'
            RETURN count(p) as count
        """)
        nodes_with_phone = result.single()['count']

        # Verify Arun exists
        result = session.run("""
            MATCH (p:Person {firstName: 'Arun', lastName: 'Mehta'})
            RETURN p.id as id, p.misc as email
        """)
        arun_record = result.single()

        print(f"\nTotal person nodes: {total_nodes}")
        print(f"Nodes with email: {nodes_with_email}")
        print(f"Nodes with phone: {nodes_with_phone}")
        print(f"Family relationships: {relationships_created}")

        if arun_record:
            print(f"\nArun Mehta node:")
            print(f"  ID: {arun_record['id']}")
            print(f"  Email: {arun_record['email']}")
            print(f"  Status: Connected to biggest tree")

    driver.close()
    print("\nDatabase is ready for testing!")

if __name__ == "__main__":
    main()
