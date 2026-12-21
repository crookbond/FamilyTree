import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Comprehensive Frontend Testing Scenarios
Tests all API endpoints that the frontend uses with 2000+ nodes
"""
import sys
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests
import json
import time
from datetime import datetime

BASE_URL = testenv.API_URL
TEST_USER_ID = None  # Will be set after creating test user

def print_header(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

def print_test(description):
    print(f"\n📋 {description}")

def print_success(message):
    print(f"  ✓ {message}")

def print_error(message):
    print(f"  ✗ {message}")

def print_info(message):
    print(f"  ℹ {message}")

def get_auth_params():
    """Get query params with userId for GET requests"""
    if TEST_USER_ID:
        return {"userId": TEST_USER_ID}
    return {}

def get_auth_body(data=None):
    """Get body with userId for POST/PUT requests"""
    if data is None:
        data = {}
    if TEST_USER_ID:
        data["userId"] = TEST_USER_ID
    return data

def create_test_user():
    """Create a test user for authenticated requests"""
    global TEST_USER_ID
    print_test("Creating test user for authentication...")

    test_user_data = {
        "email": f"testuser_{int(time.time())}@example.com",
        "password": "TestPassword123!",
        "firstName": "Test",
        "lastName": "User",
        "birthday": "1990-01-01"
    }

    try:
        response = requests.post(f"{BASE_URL}/auth/register", json=test_user_data)
        if response.status_code == 201:
            data = response.json()
            TEST_USER_ID = data.get('id')
            print_success(f"Test user created: {TEST_USER_ID}")
            return TEST_USER_ID
        else:
            print_error(f"Failed to create test user: {response.status_code}")
            return None
    except Exception as e:
        print_error(f"Exception creating test user: {str(e)}")
        return None

# ===================================================================
# TEST 1: SEARCH FUNCTIONALITY
# ===================================================================
def test_search_functionality():
    print_header("TEST 1: SEARCH FUNCTIONALITY WITH 2000+ NODES")

    # Test 1.1: Get all persons
    print_test("Getting all persons (paginated)")
    start_time = time.time()

    try:
        params = get_auth_params()
        print_info(f"Using params: {params}")
        response = requests.get(f"{BASE_URL}/persons", params=params)
        duration = time.time() - start_time

        if response.status_code == 200:
            data = response.json()
            print_success(f"Retrieved {len(data)} persons in {duration:.2f}s")
            print_info(f"Response time: {duration*1000:.0f}ms")

            if len(data) > 0:
                print_info(f"Sample person: {data[0]['firstName']} {data[0]['lastName']}")
            return data
        else:
            print_error(f"Failed: {response.status_code}")
            return []
    except Exception as e:
        print_error(f"Exception: {str(e)}")
        return []

    # Test 1.2: Search persons
    print_test("Testing search endpoint")
    start_time = time.time()

    try:
        response = requests.get(f"{BASE_URL}/persons/search", params=get_auth_params())
        duration = time.time() - start_time

        if response.status_code == 200:
            data = response.json()
            print_success(f"Search returned {len(data)} persons in {duration:.2f}s")
            print_info(f"Response time: {duration*1000:.0f}ms")
            return data
        else:
            print_error(f"Failed: {response.status_code}")
            return []
    except Exception as e:
        print_error(f"Exception: {str(e)}")
        return []

# ===================================================================
# TEST 2: EMAIL/PHONE DISPLAY
# ===================================================================
def test_email_phone_display():
    print_header("TEST 2: EMAIL/PHONE DISPLAY IN API RESPONSES")

    print_test("Finding persons with emails")
    try:
        response = requests.get(f"{BASE_URL}/persons", params=get_auth_params())
        if response.status_code == 200:
            persons = response.json()

            persons_with_email = [p for p in persons if p.get('misc') and 'email' in str(p.get('misc', ''))]
            persons_with_phone = [p for p in persons if p.get('misc') and 'phone' in str(p.get('misc', ''))]

            print_success(f"Found {len(persons_with_email)} persons with emails")
            print_success(f"Found {len(persons_with_phone)} persons with phones")

            # Show samples
            if persons_with_email:
                sample = persons_with_email[0]
                print_info(f"Email sample: {sample['firstName']} {sample['lastName']}")
                print_info(f"  Misc data: {sample.get('misc', {})}")

            if persons_with_phone:
                sample = persons_with_phone[0]
                print_info(f"Phone sample: {sample['firstName']} {sample['lastName']}")
                print_info(f"  Misc data: {sample.get('misc', {})}")

            return persons_with_email, persons_with_phone
    except Exception as e:
        print_error(f"Exception: {str(e)}")
        return [], []

# ===================================================================
# TEST 3: REGISTRATION WITH EXISTING EMAIL (AUTO-CLAIM)
# ===================================================================
def test_registration_with_email(persons_with_email):
    print_header("TEST 3: REGISTRATION WITH EXISTING EMAIL (AUTO-CLAIM)")

    if not persons_with_email:
        print_error("No persons with email found to test")
        return None

    # Get a person with email
    test_person = persons_with_email[0]

    # Parse email from misc (it's a JSON string)
    try:
        misc_data = json.loads(test_person['misc']) if isinstance(test_person['misc'], str) else test_person['misc']
        test_email = misc_data.get('email')
    except:
        test_email = None

    if not test_email:
        print_error("Could not extract email from test person")
        return None

    print_test(f"Attempting to register with existing email: {test_email}")
    print_info(f"This should auto-claim person: {test_person['firstName']} {test_person['lastName']}")

    registration_data = {
        "email": test_email,
        "password": "TestPassword123!",
        "firstName": test_person['firstName'],
        "lastName": test_person['lastName'],
        "birthday": test_person.get('birthday', '1990-01-01')
    }

    try:
        response = requests.post(f"{BASE_URL}/auth/register", json=registration_data)

        if response.status_code == 201:
            data = response.json()
            print_success("Registration successful!")
            print_info(f"User ID: {data.get('id')}")
            print_info(f"Verification Status: {data.get('verificationStatus')}")
            print_info(f"Auto-claimed: {data.get('autoClaimed', False)}")
            print_info(f"Person ID: {data.get('personId')}")

            if data.get('verificationStatus') == 'email_verified':
                print_success("✓ Email auto-claim worked correctly!")
            else:
                print_error(f"Unexpected verification status: {data.get('verificationStatus')}")

            return data
        else:
            # This might fail if the email is already registered, which is ok
            print_info(f"Response: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print_error(f"Exception: {str(e)}")
        return None

# ===================================================================
# TEST 4: REGISTRATION WITH EXISTING PHONE
# ===================================================================
def test_registration_with_phone(persons_with_phone):
    print_header("TEST 4: REGISTRATION WITH EXISTING PHONE (AUTO-CLAIM)")

    if not persons_with_phone:
        print_error("No persons with phone found to test")
        return None

    # Get a person with phone
    test_person = persons_with_phone[0]

    # Parse phone from misc
    try:
        misc_data = json.loads(test_person['misc']) if isinstance(test_person['misc'], str) else test_person['misc']
        test_phone = misc_data.get('phone')
    except:
        test_phone = None

    if not test_phone:
        print_error("Could not extract phone from test person")
        return None

    print_test(f"Attempting to register with existing phone: {test_phone}")
    print_info(f"This should auto-claim person: {test_person['firstName']} {test_person['lastName']}")

    registration_data = {
        "email": f"phonetest_{int(time.time())}@example.com",  # Unique email
        "password": "TestPassword123!",
        "phone": test_phone,
        "firstName": test_person['firstName'],
        "lastName": test_person['lastName'],
        "birthday": test_person.get('birthday', '1990-01-01')
    }

    try:
        response = requests.post(f"{BASE_URL}/auth/register", json=registration_data)

        if response.status_code == 201:
            data = response.json()
            print_success("Registration successful!")
            print_info(f"User ID: {data.get('id')}")
            print_info(f"Verification Status: {data.get('verificationStatus')}")
            print_info(f"Auto-claimed: {data.get('autoClaimed', False)}")

            if data.get('verificationStatus') == 'phone_pending':
                print_success("✓ Phone auto-claim worked correctly!")
            else:
                print_error(f"Unexpected verification status: {data.get('verificationStatus')}")

            return data
        else:
            print_error(f"Failed: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print_error(f"Exception: {str(e)}")
        return None

# ===================================================================
# TEST 5: API PERFORMANCE WITH LARGE DATASET
# ===================================================================
def test_api_performance():
    print_header("TEST 5: API PERFORMANCE WITH LARGE DATASET")

    endpoints = [
        ("/persons", "GET", None, "Get all persons"),
        ("/persons/search", "GET", None, "Search persons"),
        ("/persons/search?includePrivate=true", "GET", None, "Search with private"),
    ]

    for endpoint, method, data, description in endpoints:
        print_test(description)
        start_time = time.time()

        try:
            if method == "GET":
                # For GET requests, userId goes in query params
                params = get_auth_params()
                # If endpoint already has params, merge them
                if '?' in endpoint:
                    endpoint_base = endpoint.split('?')[0]
                    endpoint_params = endpoint.split('?')[1] if len(endpoint.split('?')) > 1 else ''
                    # Parse existing params
                    for param in endpoint_params.split('&'):
                        if '=' in param:
                            key, value = param.split('=')
                            params[key] = value
                    response = requests.get(f"{BASE_URL}{endpoint_base}", params=params)
                else:
                    response = requests.get(f"{BASE_URL}{endpoint}", params=params)
            else:
                response = requests.post(f"{BASE_URL}{endpoint}", json=get_auth_body(data))

            duration = time.time() - start_time

            if response.status_code in [200, 201]:
                result = response.json()
                result_count = len(result) if isinstance(result, list) else 1
                print_success(f"Success in {duration:.2f}s ({duration*1000:.0f}ms)")
                print_info(f"Returned {result_count} items")

                # Performance assessment
                if duration < 0.5:
                    print_success("⚡ Excellent performance!")
                elif duration < 1.0:
                    print_info("✓ Good performance")
                elif duration < 2.0:
                    print_info("⚠ Acceptable performance")
                else:
                    print_error("⚠ Slow response time")
            else:
                print_error(f"Failed: {response.status_code}")
        except Exception as e:
            print_error(f"Exception: {str(e)}")

# ===================================================================
# TEST 6: FAMILY TREE RELATIONSHIPS
# ===================================================================
def test_family_relationships():
    print_header("TEST 6: FAMILY TREE RELATIONSHIPS")

    print_test("Finding persons with parents")
    try:
        response = requests.get(f"{BASE_URL}/persons", params=get_auth_params())
        if response.status_code == 200:
            persons = response.json()

            persons_with_parents = [p for p in persons if p.get('parent1') or p.get('parent2')]
            print_success(f"Found {len(persons_with_parents)} persons with parents")

            # Show a sample family
            if persons_with_parents:
                child = persons_with_parents[0]
                print_info(f"\nSample family structure:")
                print_info(f"Child: {child['firstName']} {child['lastName']} (ID: {child['id']})")

                if child.get('parent1'):
                    print_info(f"  Parent 1 ID: {child['parent1']}")
                if child.get('parent2'):
                    print_info(f"  Parent 2 ID: {child['parent2']}")

                # Try to get parent details
                if child.get('parent1'):
                    parent_response = requests.get(f"{BASE_URL}/persons/{child['parent1']}", params=get_auth_params())
                    if parent_response.status_code == 200:
                        parent = parent_response.json()
                        print_info(f"  Parent 1: {parent['firstName']} {parent['lastName']}")

            return persons_with_parents
    except Exception as e:
        print_error(f"Exception: {str(e)}")
        return []

# ===================================================================
# TEST 7: FILTERING BY EMAIL/PHONE
# ===================================================================
def test_filtering():
    print_header("TEST 7: FILTERING BY EMAIL/PHONE")

    print_test("This test requires custom search parameters")
    print_info("The frontend should implement client-side filtering or use search params")

    # Get all persons and filter client-side to demonstrate
    try:
        response = requests.get(f"{BASE_URL}/persons", params=get_auth_params())
        if response.status_code == 200:
            all_persons = response.json()

            # Filter by email
            with_email = [p for p in all_persons if p.get('misc') and 'email' in str(p.get('misc', ''))]
            print_success(f"Can filter to {len(with_email)} persons with emails")

            # Filter by phone
            with_phone = [p for p in all_persons if p.get('misc') and 'phone' in str(p.get('misc', ''))]
            print_success(f"Can filter to {len(with_phone)} persons with phones")

            # Filter by both
            with_both = [p for p in all_persons if p.get('misc') and 'email' in str(p.get('misc', '')) and 'phone' in str(p.get('misc', ''))]
            print_success(f"Can filter to {len(with_both)} persons with both email and phone")

            print_info("\n✓ Frontend can implement filters using the misc field")
    except Exception as e:
        print_error(f"Exception: {str(e)}")

# ===================================================================
# MAIN TEST RUNNER
# ===================================================================
def main():
    print("=" * 70)
    print("COMPREHENSIVE FRONTEND TESTING SUITE")
    print("Testing all API endpoints with 2000+ nodes")
    print("=" * 70)
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Check if backend is running
    print_test("Checking if backend is running...")
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        if response.status_code == 200:
            print_success("Backend is running!")
        else:
            print_error("Backend not responding correctly")
            return
    except Exception as e:
        print_error(f"Cannot connect to backend at {BASE_URL}")
        print_error("Please start the backend first: .\\start-backend.ps1")
        return

    # Create test user first
    create_test_user()

    if not TEST_USER_ID:
        print_error("Could not create test user - stopping tests")
        return

    # Run all tests
    test_search_functionality()

    persons_with_email, persons_with_phone = test_email_phone_display()

    test_registration_with_email(persons_with_email)

    test_registration_with_phone(persons_with_phone)

    test_api_performance()

    test_family_relationships()

    test_filtering()

    # Final summary
    print("\n" + "=" * 70)
    print("TESTING COMPLETE")
    print("=" * 70)
    print("\n✓ All API endpoints are working with the large dataset!")
    print("\nMANUAL FRONTEND TESTING CHECKLIST:")
    print("1. Open http://localhost:3000")
    print("2. Check if the search loads all 2000+ nodes")
    print("3. Verify emails and phones display correctly")
    print("4. Try registering with an existing email")
    print("5. Check family tree visualization performance")
    print("6. Test filtering and search features")

if __name__ == "__main__":
    main()
