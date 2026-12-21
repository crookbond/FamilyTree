#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Quick authentication debug script"""

import sys
sys.path.insert(0, '.')

from services.neo4j_service import Neo4jService
from models.user import User

print("="*70)
print("AUTHENTICATION DEBUG")
print("="*70)

# Test connection
print("\n1. Testing Neo4j connection...")
try:
    service = Neo4jService()
    with service.driver.session(database="system") as session:
        result = session.run("RETURN 1 as test")
        result.single()
    print("   ✓ Connected to Neo4j")
except Exception as e:
    print(f"   ✗ Connection failed: {e}")
    sys.exit(1)

# Check if database exists, create if not
print("\n2. Checking for 'familytree' database...")
try:
    with service.driver.session(database="system") as session:
        # Check if database exists
        result = session.run("SHOW DATABASES")
        databases = [record["name"] for record in result]

        if testenv.DATABASE in databases:
            print("   ✓ Database 'familytree' exists")
        else:
            print("   Database 'familytree' does not exist")
            print("   Creating database 'familytree'...")
            session.run("CREATE DATABASE `familytree-test` IF NOT EXISTS")
            print("   ✓ Database created")

        # Test connection to familytree database
        with service.driver.session(database=testenv.DATABASE) as test_session:
            test_session.run("RETURN 1")
        print("   ✓ Can connect to 'familytree' database")

except Exception as e:
    print(f"   ✗ Database check/creation failed: {e}")
    print("   Note: Make sure you're using Neo4j 4.0+ which supports multiple databases")
    # Continue anyway - might be using default database
    print("   Continuing with default database...")

# Count users
print("\n3. Checking users in database...")
try:
    with service.driver.session(database=service.database) as session:
        result = session.run("MATCH (u:User) RETURN count(u) as count")
        count = result.single()['count']
        print(f"   Found {count} user(s)")

        if count > 0:
            # Show users
            result = session.run("MATCH (u:User) RETURN u.email as email, u.firstName as firstName, u.lastName as lastName")
            print("\n   Users in database:")
            for record in result:
                print(f"   - {record['email']} ({record['firstName']} {record['lastName']})")
except Exception as e:
    print(f"   ✗ Error: {e}")

# Test creating a user
print("\n4. Creating test user...")
test_email = "debug@test.com"
test_password = "test123"

try:
    # Delete if exists
    with service.driver.session(database=service.database) as session:
        session.run("MATCH (u:User {email: $email}) DELETE u", email=test_email)

    # Create new
    user_data = {
        'email': test_email,
        'password': test_password,
        'firstName': 'Debug',
        'lastName': 'User',
        'birthday': '2000-01-01'
    }

    user = service.create_user(user_data)
    print(f"   ✓ Created user: {user.email}")
    print(f"   Password hash: {user.password_hash[:50]}...")

except Exception as e:
    print(f"   ✗ Error creating user: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test authentication
print("\n5. Testing authentication...")
try:
    auth_user = service.authenticate_user(test_email, test_password)
    if auth_user:
        print(f"   ✓ Authentication SUCCESS")
        print(f"   User: {auth_user.first_name} {auth_user.last_name}")
    else:
        print(f"   ✗ Authentication FAILED")

        # Debug why
        print("\n   Debugging failure...")
        user = service.get_user_by_email(test_email)
        if user:
            print(f"   User found: {user.email}")
            print(f"   Hash in DB: {user.password_hash[:50]}...")

            # Test password verification
            result = User.verify_password(test_password, user.password_hash)
            print(f"   Password verify: {result}")
        else:
            print(f"   User not found!")

except Exception as e:
    print(f"   ✗ Error: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*70)
print("DEBUG COMPLETE")
print("="*70)
