#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Test authentication functionality
Run this to diagnose authentication issues
"""

from services.neo4j_service import Neo4jService
from models.user import User
import sys

def test_authentication():
    """Test user registration and authentication"""
    print("=" * 70)
    print("AUTHENTICATION TEST")
    print("=" * 70)

    try:
        service = Neo4jService()
        print("\n✓ Connected to Neo4j")

        # Test data
        test_email = "test@example.com"
        test_password = "TestPass123"

        print(f"\nTest credentials:")
        print(f"  Email: {test_email}")
        print(f"  Password: {test_password}")

        # Step 1: Check if user exists
        print("\n" + "-" * 70)
        print("STEP 1: Checking for existing user")
        print("-" * 70)

        existing_user = service.get_user_by_email(test_email)
        if existing_user:
            print(f"✓ User exists: {existing_user.first_name} {existing_user.last_name}")
            print(f"  User ID: {existing_user.id}")
            print(f"  Password hash (first 50 chars): {existing_user.password_hash[:50]}...")
            print(f"  Hash length: {len(existing_user.password_hash)}")

            # Determine hash type
            if existing_user.password_hash.startswith('$2b$'):
                print(f"  Hash type: bcrypt (NEW)")
            elif len(existing_user.password_hash) == 64:
                print(f"  Hash type: SHA-256 (LEGACY)")
            else:
                print(f"  Hash type: UNKNOWN")

            # Step 2: Test password verification
            print("\n" + "-" * 70)
            print("STEP 2: Testing password verification")
            print("-" * 70)

            # Test correct password
            result = User.verify_password(test_password, existing_user.password_hash)
            print(f"  Correct password: {'✓ PASS' if result else '✗ FAIL'}")

            # Test wrong password
            wrong_result = User.verify_password("WrongPassword123", existing_user.password_hash)
            print(f"  Wrong password: {'✓ CORRECTLY REJECTED' if not wrong_result else '✗ FAIL - ACCEPTED WRONG PASSWORD'}")

            # Step 3: Test authenticate_user function
            print("\n" + "-" * 70)
            print("STEP 3: Testing authenticate_user function")
            print("-" * 70)

            auth_user = service.authenticate_user(test_email, test_password)
            if auth_user:
                print(f"✓ Authentication successful")
                print(f"  User: {auth_user.first_name} {auth_user.last_name}")
            else:
                print(f"✗ Authentication FAILED")
                print(f"  This is the bug!")

            # Try wrong password
            auth_user_wrong = service.authenticate_user(test_email, "WrongPassword123")
            if not auth_user_wrong:
                print(f"✓ Wrong password correctly rejected")
            else:
                print(f"✗ Wrong password was accepted (BUG!)")

        else:
            print("✗ User does not exist")
            print("\nCreating new test user...")

            # Create test user
            user_data = {
                'email': test_email,
                'password': test_password,
                'firstName': 'Test',
                'lastName': 'User',
                'birthday': '1990-01-01'
            }

            new_user = service.create_user(user_data)
            print(f"✓ User created: {new_user.first_name} {new_user.last_name}")
            print(f"  User ID: {new_user.id}")
            print(f"  Password hash (first 50 chars): {new_user.password_hash[:50]}...")
            print(f"  Hash type: {'bcrypt (NEW)' if new_user.password_hash.startswith('$2b$') else 'SHA-256 (LEGACY)'}")

            # Test authentication with new user
            print("\nTesting authentication with newly created user...")
            auth_user = service.authenticate_user(test_email, test_password)
            if auth_user:
                print(f"✓ Authentication successful")
            else:
                print(f"✗ Authentication FAILED (BUG!)")

        print("\n" + "=" * 70)
        print("TEST COMPLETE")
        print("=" * 70)

    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        print("\nMake sure:")
        print("  1. Neo4j is running")
        print("  2. Connection settings in .env are correct")
        sys.exit(1)

if __name__ == "__main__":
    test_authentication()
