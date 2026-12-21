#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
# -*- coding: utf-8 -*-
"""
Test authentication middleware for protected endpoints
Tests that @require_auth decorator properly protects endpoints
"""

import sys
import os

# Set UTF-8 encoding for Windows
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from services.neo4j_service import Neo4jService
from models.user import User
import requests
import json

# Configuration
BASE_URL = testenv.API_URL

def cleanup_test_data(service):
    """Clean up test users and persons"""
    try:
        # Delete test users
        with service.driver.session(database=service.database) as session:
            session.run("MATCH (u:User) WHERE u.email STARTS WITH 'authtest' DELETE u")
            session.run("MATCH (p:Person) WHERE p.firstName = 'AuthTest' DELETE p")
        print("✓ Cleaned up test data")
    except Exception as e:
        print(f"Warning: Cleanup error: {e}")

def test_authentication_middleware():
    """Test authentication middleware functionality"""
    print("=" * 70)
    print("AUTHENTICATION MIDDLEWARE TEST")
    print("=" * 70)

    try:
        service = Neo4jService()
        print("\n✓ Connected to Neo4j")

        # Cleanup any existing test data
        cleanup_test_data(service)

        # Test data
        test_email = "authtest@example.com"
        test_password = "TestPass123"

        # Step 1: Create a test user
        print("\n" + "-" * 70)
        print("STEP 1: Creating test user")
        print("-" * 70)

        user_data = {
            'email': test_email,
            'password': test_password,
            'firstName': 'AuthTest',
            'lastName': 'User',
            'birthday': '1990-01-01'
        }

        # Register via API
        response = requests.post(f"{BASE_URL}/auth/register", json=user_data)
        if response.status_code == 201:
            result = response.json()
            user_id = result['id']
            print(f"✓ User created via API: {result['firstName']} {result['lastName']}")
            print(f"  User ID: {user_id}")
        else:
            print(f"✗ Failed to create user: {response.status_code}")
            print(f"  Response: {response.text}")
            return False

        # Step 2: Test protected endpoint WITHOUT userId (should fail with 401)
        print("\n" + "-" * 70)
        print("STEP 2: Test protected endpoint WITHOUT userId (should fail)")
        print("-" * 70)

        response = requests.get(f"{BASE_URL}/persons")
        if response.status_code == 401:
            print(f"✓ Correctly rejected request without userId (401)")
            error_msg = response.json().get('error', '')
            print(f"  Error message: {error_msg}")
        else:
            print(f"✗ SECURITY ISSUE: Endpoint allowed access without userId")
            print(f"  Status: {response.status_code}")
            return False

        # Step 3: Test protected endpoint WITH invalid userId (should fail with 401)
        print("\n" + "-" * 70)
        print("STEP 3: Test protected endpoint WITH invalid userId (should fail)")
        print("-" * 70)

        response = requests.get(f"{BASE_URL}/persons", params={'userId': 'invalid-user-id-12345'})
        if response.status_code == 401:
            print(f"✓ Correctly rejected request with invalid userId (401)")
            error_msg = response.json().get('error', '')
            print(f"  Error message: {error_msg}")
        else:
            print(f"✗ SECURITY ISSUE: Endpoint allowed access with invalid userId")
            print(f"  Status: {response.status_code}")
            return False

        # Step 4: Test protected endpoint WITH valid userId (should succeed)
        print("\n" + "-" * 70)
        print("STEP 4: Test protected endpoint WITH valid userId (should succeed)")
        print("-" * 70)

        response = requests.get(f"{BASE_URL}/persons", params={'userId': user_id})
        if response.status_code == 200:
            persons = response.json()
            print(f"✓ Successfully accessed endpoint with valid userId (200)")
            print(f"  Retrieved {len(persons)} persons")
        else:
            print(f"✗ Failed to access endpoint with valid userId")
            print(f"  Status: {response.status_code}")
            print(f"  Response: {response.text}")
            return False

        # Step 5: Test multiple protected endpoints
        print("\n" + "-" * 70)
        print("STEP 5: Test multiple protected endpoints")
        print("-" * 70)

        protected_endpoints = [
            ('GET', '/persons/search', {}),
            ('GET', f'/persons/{user_id}', {}),
        ]

        all_passed = True
        for method, endpoint, data in protected_endpoints:
            # Test without userId
            if method == 'GET':
                response = requests.get(f"{BASE_URL}{endpoint}")
            else:
                response = requests.post(f"{BASE_URL}{endpoint}", json=data)

            if response.status_code == 401:
                print(f"  ✓ {method} {endpoint} - correctly rejected without userId")
            else:
                print(f"  ✗ {method} {endpoint} - SECURITY ISSUE: allowed without userId")
                all_passed = False

            # Test with valid userId
            if method == 'GET':
                response = requests.get(f"{BASE_URL}{endpoint}", params={'userId': user_id})
            else:
                data['userId'] = user_id
                response = requests.post(f"{BASE_URL}{endpoint}", json=data)

            if response.status_code in [200, 404]:  # 404 is OK if resource doesn't exist
                print(f"  ✓ {method} {endpoint} - correctly allowed with userId")
            else:
                print(f"  ✗ {method} {endpoint} - failed with userId: {response.status_code}")
                all_passed = False

        if not all_passed:
            return False

        # Step 6: Cleanup
        print("\n" + "-" * 70)
        print("STEP 6: Cleanup")
        print("-" * 70)
        cleanup_test_data(service)

        print("\n" + "=" * 70)
        print("ALL AUTHENTICATION MIDDLEWARE TESTS PASSED!")
        print("=" * 70)
        return True

    except requests.exceptions.ConnectionError:
        print("\n✗ ERROR: Could not connect to backend server")
        print("  Make sure the Flask server is running in test mode: python app.py --test")
        return False
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_authentication_middleware()
    sys.exit(0 if success else 1)
