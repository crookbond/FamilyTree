#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Script to check if a user is connected to the family tree and optionally connect them.
Usage: python connect_user_to_tree.py <email>
"""
import sys
import os
from dotenv import load_dotenv

load_dotenv()

from services.neo4j_service import Neo4jService

def main():
    if len(sys.argv) < 2:
        email = 'owner@example.test'  # Default email
    else:
        email = sys.argv[1]

    print(f"Checking tree connection for: {email}\n")

    service = Neo4jService(
        uri=os.getenv('NEO4J_URI'),
        user=os.getenv('NEO4J_USER'),
        password=os.getenv('NEO4J_PASSWORD'),
        database=testenv.DATABASE
    )

    try:
        # Find user
        user = service.get_user_by_email(email)
        if not user:
            print(f"❌ User not found with email: {email}")
            print("\nThe user needs to register first.")
            return

        print(f"✓ User found: {user.first_name} {user.last_name}")
        print(f"  User ID: {user.id}\n")

        # Find their person node
        all_persons = service.get_all_persons()
        user_person = None
        for p in all_persons:
            if p.claimed_by == user.id:
                user_person = p
                break

        if not user_person:
            print("❌ No person node found for this user")
            print("\nThis should have been created during registration.")
            print("The user may need to re-register or claim a person node.")
            return

        print(f"✓ Person node found: {user_person.first_name} {user_person.last_name}")
        print(f"  Person ID: {user_person.id}\n")

        # Check connections
        print("Connection status:")
        print(f"  Parents: {user_person.parent_1 or 'None'}, {user_person.parent_2 or 'None'}")
        print(f"  Spouse: {user_person.spouse if user_person.spouse else 'None'}")
        print(f"  Children: {len(user_person.children) if user_person.children else 0} children\n")

        has_connections = (user_person.parent_1 or user_person.parent_2 or
                          (user_person.children and len(user_person.children) > 0) or
                          (user_person.spouse and len(user_person.spouse) > 0))

        if has_connections:
            print("✓ Node IS connected to the tree!")
            print("\nThis person has at least one relationship and will appear in the family tree.")
        else:
            print("⚠ Node is NOT connected to the tree")
            print("\nTo connect this person to the tree, you can:")
            print("\n1. Use the \"Ask or tell\" box in the Dashboard (each change is confirmed first):")
            print('   - Type: "my dad is John Doe"')
            print('   - Type: "my mom is Jane Doe"')
            print('   - Type: "Sarah is my sister"')
            print("\n2. Have another family member add them as a relative")
            print("\n3. Use parent/child claim requests to connect to existing nodes")

            # Optionally show all available persons to connect to
            print("\n" + "="*60)
            response = input("\nWould you like to see all available persons in the tree? (y/n): ")
            if response.lower() == 'y':
                print(f"\nTotal persons in database: {len(all_persons)}")
                print("\nAvailable persons (showing first 20):")
                for i, p in enumerate(all_persons[:20]):
                    claimed = "✓ Claimed" if p.claimed_by else "○ Unclaimed"
                    print(f"  {i+1}. {p.first_name} {p.last_name} ({p.birthday or 'no birthday'}) - {claimed}")

    finally:
        service.close()

if __name__ == '__main__':
    main()
