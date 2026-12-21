#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
# -*- coding: utf-8 -*-
"""
Test phone support in registration
Tests auto-claiming with email and phone matching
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
        with service.driver.session(database=service.database) as session:
            session.run("MATCH (u:User) WHERE u.email STARTS WITH 'phonetest' DELETE u")
            session.run("MATCH (p:Person) WHERE p.firstName = 'PhoneTest' DELETE p")
        print("✓ Cleaned up test data")
    except Exception as e:
        print(f"Warning: Cleanup error: {e}")

def test_phone_registration():
    """Test phone support in registration with auto-claiming"""
    print("=" * 70)
    print("PHONE REGISTRATION TEST")
    print("=" * 70)

    try:
        service = Neo4jService()
        print("\n✓ Connected to Neo4j")

        # Cleanup any existing test data
        cleanup_test_data(service)

        # Test Scenario 1: Email match (highest priority)
        print("\n" + "=" * 70)
        print("SCENARIO 1: Email Match (Auto-claim with email verification)")
        print("=" * 70)

        # Create an unclaimed person node with email
        person_data_1 = {
            'firstName': 'PhoneTest',
            'lastName': 'EmailMatch',
            'birthday': '1985-05-15',
            'location': 'Test City',
            'misc': {'email': 'phonetest1@example.com'}
        }
        person1 = service.create_person(person_data_1)
        print(f"✓ Created unclaimed person node: {person1.first_name} {person1.last_name}")
        print(f"  Person ID: {person1.id}")
        print(f"  Email in misc: {person1.misc.get('email')}")

        # Register user with matching email
        user_data_1 = {
            'email': 'phonetest1@example.com',
            'password': 'TestPass123',
            'firstName': 'PhoneTest',
            'lastName': 'EmailMatch',
            'birthday': '1985-05-15',
            'phone': '+1234567890'
        }

        response = requests.post(f"{BASE_URL}/auth/register", json=user_data_1)
        if response.status_code == 201:
            result = response.json()
            print(f"✓ User registered successfully")
            print(f"  User ID: {result['id']}")
            print(f"  Verification Status: {result.get('verificationStatus')}")
            print(f"  Auto-claimed: {result.get('autoClaimed', False)}")

            # Verify email match auto-claimed
            if result.get('verificationStatus') == 'email_verified':
                print(f"✓ Correctly set verificationStatus to 'email_verified'")
            else:
                print(f"✗ Wrong verificationStatus: {result.get('verificationStatus')}")
                return False

            # Verify person was claimed
            if result.get('person', {}).get('id') == person1.id:
                print(f"✓ Correctly auto-claimed person node")
            else:
                print(f"✗ Failed to auto-claim person node")
                return False
        else:
            print(f"✗ Registration failed: {response.status_code}")
            print(f"  Response: {response.text}")
            return False

        # Test Scenario 2: Phone match (second priority)
        print("\n" + "=" * 70)
        print("SCENARIO 2: Phone Match (Auto-claim with phone pending verification)")
        print("=" * 70)

        # Create an unclaimed person node with phone
        person_data_2 = {
            'firstName': 'PhoneTest',
            'lastName': 'PhoneMatch',
            'birthday': '1990-08-20',
            'location': 'Test City',
            'misc': {'phone': '+9876543210'}
        }
        person2 = service.create_person(person_data_2)
        print(f"✓ Created unclaimed person node: {person2.first_name} {person2.last_name}")
        print(f"  Person ID: {person2.id}")
        print(f"  Phone in misc: {person2.misc.get('phone')}")

        # Register user with matching phone
        user_data_2 = {
            'email': 'phonetest2@example.com',
            'password': 'TestPass123',
            'firstName': 'PhoneTest',
            'lastName': 'PhoneMatch',
            'birthday': '1990-08-20',
            'phone': '+9876543210'
        }

        response = requests.post(f"{BASE_URL}/auth/register", json=user_data_2)
        if response.status_code == 201:
            result = response.json()
            print(f"✓ User registered successfully")
            print(f"  User ID: {result['id']}")
            print(f"  Verification Status: {result.get('verificationStatus')}")
            print(f"  Auto-claimed: {result.get('autoClaimed', False)}")

            # Verify phone match auto-claimed with pending verification
            if result.get('verificationStatus') == 'phone_pending':
                print(f"✓ Correctly set verificationStatus to 'phone_pending'")
            else:
                print(f"✗ Wrong verificationStatus: {result.get('verificationStatus')}")
                return False

            # Verify person was claimed
            if result.get('person', {}).get('id') == person2.id:
                print(f"✓ Correctly auto-claimed person node")
            else:
                print(f"✗ Failed to auto-claim person node")
                return False

            # Verify phone fields in user
            if result.get('phone') == '+9876543210':
                print(f"✓ User phone field saved correctly")
            else:
                print(f"✗ User phone field not saved: {result.get('phone')}")
                return False

            if result.get('phoneVerified') == False:
                print(f"✓ Phone verification status correctly set to False")
            else:
                print(f"✗ Phone verification status wrong: {result.get('phoneVerified')}")
                return False
        else:
            print(f"✗ Registration failed: {response.status_code}")
            print(f"  Response: {response.text}")
            return False

        # Test Scenario 3: Name + Birthday match (third priority - manual claim)
        print("\n" + "=" * 70)
        print("SCENARIO 3: Name+Birthday Match (Manual claim required)")
        print("=" * 70)

        # Create an unclaimed person node with no email/phone
        person_data_3 = {
            'firstName': 'PhoneTest',
            'lastName': 'NameMatch',
            'birthday': '1995-12-10',
            'location': 'Test City',
            'misc': {}
        }
        person3 = service.create_person(person_data_3)
        print(f"✓ Created unclaimed person node: {person3.first_name} {person3.last_name}")
        print(f"  Person ID: {person3.id}")

        # Register user with matching name + birthday
        user_data_3 = {
            'email': 'phonetest3@example.com',
            'password': 'TestPass123',
            'firstName': 'PhoneTest',
            'lastName': 'NameMatch',
            'birthday': '1995-12-10',
            'phone': '+5555555555'
        }

        response = requests.post(f"{BASE_URL}/auth/register", json=user_data_3)
        if response.status_code == 201:
            result = response.json()
            print(f"✓ User registered successfully")
            print(f"  User ID: {result['id']}")
            print(f"  Verification Status: {result.get('verificationStatus')}")
            print(f"  Requires Claim: {result.get('requiresClaim', False)}")

            # Verify manual claim required
            if result.get('verificationStatus') == 'manual_claim_required':
                print(f"✓ Correctly set verificationStatus to 'manual_claim_required'")
            else:
                print(f"✗ Wrong verificationStatus: {result.get('verificationStatus')}")
                return False

            if result.get('requiresClaim') == True:
                print(f"✓ Correctly set requiresClaim to True")
            else:
                print(f"✗ requiresClaim should be True")
                return False

            # Verify matchedPerson provided
            if result.get('matchedPerson', {}).get('id') == person3.id:
                print(f"✓ Correctly provided matchedPerson")
            else:
                print(f"✗ Failed to provide matchedPerson")
                return False
        else:
            print(f"✗ Registration failed: {response.status_code}")
            print(f"  Response: {response.text}")
            return False

        # Test Scenario 4: No match (create new node)
        print("\n" + "=" * 70)
        print("SCENARIO 4: No Match (Create new person node)")
        print("=" * 70)

        user_data_4 = {
            'email': 'phonetest4@example.com',
            'password': 'TestPass123',
            'firstName': 'PhoneTest',
            'lastName': 'NoMatch',
            'birthday': '2000-01-01',
            'phone': '+1111111111'
        }

        response = requests.post(f"{BASE_URL}/auth/register", json=user_data_4)
        if response.status_code == 201:
            result = response.json()
            print(f"✓ User registered successfully")
            print(f"  User ID: {result['id']}")
            print(f"  Verification Status: {result.get('verificationStatus')}")

            # Verify new node created
            if result.get('verificationStatus') == 'new_node_created':
                print(f"✓ Correctly set verificationStatus to 'new_node_created'")
            else:
                print(f"✗ Wrong verificationStatus: {result.get('verificationStatus')}")
                return False

            # Verify person node created and claimed
            if result.get('person', {}).get('claimedBy') == result['id']:
                print(f"✓ New person node created and claimed")
            else:
                print(f"✗ Failed to create and claim new person node")
                return False

            # Verify phone in person misc
            person_misc = result.get('person', {}).get('misc', {})
            if person_misc.get('phone') == '+1111111111':
                print(f"✓ Phone saved in person.misc")
            else:
                print(f"✗ Phone not saved in person.misc: {person_misc}")
                return False
        else:
            print(f"✗ Registration failed: {response.status_code}")
            print(f"  Response: {response.text}")
            return False

        # Cleanup
        print("\n" + "-" * 70)
        print("Cleanup")
        print("-" * 70)
        cleanup_test_data(service)

        print("\n" + "=" * 70)
        print("ALL PHONE REGISTRATION TESTS PASSED!")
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
    success = test_phone_registration()
    sys.exit(0 if success else 1)
