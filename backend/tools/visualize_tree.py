import toolenv  # noqa: F401  must stay first: picks prod (default) or --test database
"""
Visualize the family tree structure
Creates a graph visualization of family relationships
"""
import sys
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from neo4j import GraphDatabase
import json

NEO4J_URI = toolenv.NEO4J_URI
NEO4J_USER = toolenv.NEO4J_USER
NEO4J_PASSWORD = toolenv.NEO4J_PASSWORD
NEO4J_DATABASE = toolenv.DATABASE

def connect_neo4j():
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    driver.verify_connectivity()
    return driver

def get_tree_statistics(driver):
    """Get statistics about the family trees"""
    with driver.session(database=NEO4J_DATABASE) as session:
        # Simple approach: get all persons with family relationships
        # grouped by finding connected persons through parent relationships
        result = session.run("""
            MATCH (p:Person)
            WHERE EXISTS { (:Person)-[:PARENT_OF]->(p) }
            RETURN collect(DISTINCT p.id) as all_person_ids, count(p) as total
        """)

        record = result.single()
        if record:
            return [{
                'size': record['total'],
                'person_ids': record['all_person_ids']
            }]
        return []

def get_family_tree_data(driver, person_ids, max_depth=4):
    """Get detailed family tree data for visualization"""
    with driver.session(database=NEO4J_DATABASE) as session:
        # Get all persons in the tree
        result = session.run("""
            MATCH (p:Person)
            WHERE p.id IN $person_ids
            RETURN p.id as id,
                   p.firstName as firstName,
                   p.lastName as lastName,
                   p.birthday as birthday,
                   p.gender as gender,
                   head([(x:Person)-[:PARENT_OF {slot: 1}]->(p) | x.id]) as parent1,
                   head([(x:Person)-[:PARENT_OF {slot: 2}]->(p) | x.id]) as parent2,
                   p.misc as misc
            ORDER BY p.birthday
        """, person_ids=person_ids)

        persons = []
        for record in result:
            persons.append({
                'id': record['id'],
                'name': f"{record['firstName']} {record['lastName']}",
                'firstName': record['firstName'],
                'lastName': record['lastName'],
                'birthday': record['birthday'],
                'gender': record['gender'],
                'parent1': record['parent1'],
                'parent2': record['parent2'],
                'misc': record['misc']
            })

        return persons

def create_ascii_tree(persons, root_id=None):
    """Create an ASCII representation of the tree"""

    # Build lookup dictionaries
    person_by_id = {p['id']: p for p in persons}
    children_by_parent = {}

    for person in persons:
        parent1 = person.get('parent1')
        parent2 = person.get('parent2')

        if parent1:
            if parent1 not in children_by_parent:
                children_by_parent[parent1] = []
            children_by_parent[parent1].append(person['id'])
        if parent2:
            if parent2 not in children_by_parent:
                children_by_parent[parent2] = []
            children_by_parent[parent2].append(person['id'])

    # Remove duplicates
    for parent_id in children_by_parent:
        children_by_parent[parent_id] = list(set(children_by_parent[parent_id]))

    # Find root nodes (people without parents in this tree)
    root_nodes = [p['id'] for p in persons if not p.get('parent1') and not p.get('parent2')]

    # If no root nodes found, find oldest person
    if not root_nodes and persons:
        oldest = min(persons, key=lambda p: p.get('birthday', '9999-99-99'))
        root_nodes = [oldest['id']]

    # Print tree structure
    output = []
    output.append("=" * 80)
    output.append("FAMILY TREE VISUALIZATION")
    output.append("=" * 80)
    output.append(f"\nTotal persons in tree: {len(persons)}")
    output.append(f"Root nodes (no parents): {len(root_nodes)}")
    output.append(f"Total parent-child relationships: {sum(len(children) for children in children_by_parent.values())}")
    output.append("\n" + "=" * 80)
    output.append("TREE STRUCTURE")
    output.append("=" * 80)

    def print_person(person_id, prefix="", is_last=True):
        """Recursively print person and their children"""
        if person_id not in person_by_id:
            return

        person = person_by_id[person_id]

        # Format person info
        name = person['name']
        birthday = person.get('birthday', 'Unknown')
        gender = person.get('gender', '?')

        # Check for email/phone
        misc_info = ""
        if person.get('misc'):
            try:
                misc = json.loads(person['misc']) if isinstance(person['misc'], str) else person['misc']
                if misc.get('email'):
                    misc_info = f" 📧 {misc['email']}"
                elif misc.get('phone'):
                    misc_info = f" 📱 {misc['phone']}"
            except:
                pass

        # Print this person
        connector = "└── " if is_last else "├── "
        gender_icon = "♂" if gender == "Male" else "♀" if gender == "Female" else "⚥"
        output.append(f"{prefix}{connector}{name} ({birthday}) {gender_icon}{misc_info}")

        # Print children
        children = children_by_parent.get(person_id, [])
        if children:
            extension = "    " if is_last else "│   "
            for i, child_id in enumerate(sorted(children, key=lambda cid: person_by_id.get(cid, {}).get('birthday', '9999'))):
                is_last_child = (i == len(children) - 1)
                print_person(child_id, prefix + extension, is_last_child)

    # Print each root and its descendants
    for i, root_id in enumerate(root_nodes[:5]):  # Limit to 5 root trees
        if i > 0:
            output.append("\n" + "-" * 80)
        print_person(root_id)

    if len(root_nodes) > 5:
        output.append(f"\n... and {len(root_nodes) - 5} more root trees")

    return "\n".join(output)

def create_graphviz_dot(persons, output_file="family_tree.dot"):
    """Create a Graphviz DOT file for visualization"""

    lines = []
    lines.append("digraph FamilyTree {")
    lines.append("    rankdir=TB;")
    lines.append("    node [shape=box, style=rounded];")
    lines.append("")

    # Create nodes
    person_by_id = {p['id']: p for p in persons}

    for person in persons[:100]:  # Limit to 100 nodes for readability
        name = person['name'].replace('"', '\\"')
        birthday = person.get('birthday', 'Unknown')
        gender = person.get('gender', '?')

        # Color by gender
        color = "#ADD8E6" if gender == "Male" else "#FFB6C1" if gender == "Female" else "#E0E0E0"

        # Check for special markers
        misc_marker = ""
        if person.get('misc'):
            try:
                misc = json.loads(person['misc']) if isinstance(person['misc'], str) else person['misc']
                if misc.get('email'):
                    misc_marker = "\\n📧"
                elif misc.get('phone'):
                    misc_marker = "\\n📱"
            except:
                pass

        # Special highlighting for Arun Mehta
        if person['firstName'] == 'Arun' and person['lastName'] == 'Mehta':
            color = "#FFD700"  # Gold
            misc_marker += "\\n⭐"

        node_id = person['id'][:8]  # Use short ID
        lines.append(f'    "{node_id}" [label="{name}\\n{birthday}{misc_marker}", fillcolor="{color}", style="filled,rounded"];')

    lines.append("")

    # Create edges (parent-child relationships)
    for person in persons[:100]:
        child_id = person['id'][:8]

        if person.get('parent1') and person['parent1'] in person_by_id:
            parent_id = person['parent1'][:8]
            lines.append(f'    "{parent_id}" -> "{child_id}";')

        if person.get('parent2') and person['parent2'] in person_by_id:
            parent_id = person['parent2'][:8]
            lines.append(f'    "{parent_id}" -> "{child_id}";')

    lines.append("}")

    # Write to file
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines))

    return output_file

def main():
    print("Connecting to Neo4j...")
    driver = connect_neo4j()

    print("Analyzing family trees...")
    trees = get_tree_statistics(driver)

    if not trees:
        print("No family trees found in database!")
        return

    print(f"\nFound {len(trees)} family trees:")
    for i, tree in enumerate(trees[:10], 1):
        print(f"  {i}. Tree with {tree['size']} persons")

    # Get data for the largest tree
    largest_tree = trees[0]
    print(f"\n Visualizing largest tree ({largest_tree['size']} persons)...")

    # Limit to reasonable size for visualization
    person_ids_to_visualize = largest_tree['person_ids'][:100]
    persons = get_family_tree_data(driver, person_ids_to_visualize)

    print(f"Retrieved {len(persons)} persons for visualization\n")

    # Create ASCII visualization
    ascii_tree = create_ascii_tree(persons)
    print(ascii_tree)

    # Save to file
    with open("family_tree_ascii.txt", 'w', encoding='utf-8') as f:
        f.write(ascii_tree)
    print(f"\n✓ ASCII tree saved to: family_tree_ascii.txt")

    # Create Graphviz DOT file
    dot_file = create_graphviz_dot(persons)
    print(f"✓ Graphviz DOT file saved to: {dot_file}")
    print("\nTo generate a visual graph:")
    print("  1. Install Graphviz: https://graphviz.org/download/")
    print("  2. Run: dot -Tpng family_tree.dot -o family_tree.png")
    print("  3. Or use online viewer: https://dreampuf.github.io/GraphvizOnline/")

    # Create a statistics summary
    print("\n" + "=" * 80)
    print("TREE STATISTICS")
    print("=" * 80)

    with_email = sum(1 for p in persons if p.get('misc') and 'email' in str(p.get('misc', '')))
    with_phone = sum(1 for p in persons if p.get('misc') and 'phone' in str(p.get('misc', '')))
    males = sum(1 for p in persons if p.get('gender') == 'Male')
    females = sum(1 for p in persons if p.get('gender') == 'Female')
    with_parents = sum(1 for p in persons if p.get('parent1') or p.get('parent2'))

    print(f"Total persons displayed: {len(persons)}")
    print(f"With email: {with_email}")
    print(f"With phone: {with_phone}")
    print(f"Males: {males}")
    print(f"Females: {females}")
    print(f"With parents: {with_parents}")

    # Find Arun
    arun = next((p for p in persons if p['firstName'] == 'Arun' and p['lastName'] == 'Mehta'), None)
    if arun:
        print(f"\n⭐ Arun Mehta found in this tree!")
        print(f"   Birthday: {arun.get('birthday')}")
        if arun.get('parent1'):
            parent = next((p for p in persons if p['id'] == arun['parent1']), None)
            if parent:
                print(f"   Parent 1: {parent['name']}")

    driver.close()
    print("\n✓ Visualization complete!")

if __name__ == "__main__":
    main()
