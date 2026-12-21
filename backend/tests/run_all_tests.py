#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Master test script to run all backend tests"""

import sys
import subprocess
import time
from datetime import datetime

print("=" * 70)
print("RUNNING ALL BACKEND TESTS")
print("=" * 70)
print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print()

# List of test scripts to run
tests = [
    ('test_authentication_middleware.py', 'Authentication Middleware'),
    ('test_invites.py', 'Invites: the only way to claim a profile'),
    ('test_add_parents.py', 'Adding Parents'),
    ('test_add_siblings.py', 'Adding Siblings'),
    ('test_add_spouses.py', 'Adding Spouses'),
    ('test_update_profile.py', 'Updating Profile'),
    ('test_link_verification.py', 'Link Verification & Merges'),
    ('test_people_add.py', 'People: adding'),
    ('test_people_query.py', 'People: querying'),
    ('test_people_remove.py', 'People: removing'),
    ('test_auth_tokens.py', 'Sign-in tokens'),
    ('test_kinship_engine.py', 'Kinship engine vs answer key'),
    ('test_assistant_sentences.py', 'Assistant: sentences in any language'),
    ('test_family_tree.py', 'Family tree in one request'),
    ('test_pictures.py', 'Pictures, links and AI pictures'),
    ('test_google_login.py', 'Sign in with Google'),
    ('test_person_details.py', 'Person details'),
    ('test_stewardship.py', 'Deceased profiles: relatives, steward, history'),
    ('test_phone_login.py', 'Sign in with a phone number'),
]

# Tests that talk to the Claude API or load the 1,000-person seed need longer
SLOW = {'test_assistant_sentences.py': 600, 'test_kinship_engine.py': 300, 'test_family_tree.py': 300, 'test_pictures.py': 300}

# Track results
results = []
total_tests = len(tests)
passed_tests = 0
failed_tests = 0

# Run each test
for i, (test_file, test_name) in enumerate(tests, 1):
    print(f"\n{'=' * 70}")
    print(f"TEST {i}/{total_tests}: {test_name}")
    print(f"File: tests/{test_file}")
    print('=' * 70)

    start_time = time.time()

    try:
        # Run the test script
        result = subprocess.run(
            [sys.executable, f'tests/{test_file}'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=SLOW.get(test_file, 60)
        )

        duration = time.time() - start_time

        # Print the output
        print(result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr)

        # Check if test passed
        if result.returncode == 0:
            status = "PASSED"
            passed_tests += 1
        else:
            status = "FAILED"
            failed_tests += 1

        results.append({
            'name': test_name,
            'file': test_file,
            'status': status,
            'duration': duration,
            'exit_code': result.returncode
        })

        print(f"\nTest Status: {status} (duration: {duration:.2f}s)")

    except subprocess.TimeoutExpired:
        duration = time.time() - start_time
        status = "TIMEOUT"
        failed_tests += 1
        results.append({
            'name': test_name,
            'file': test_file,
            'status': status,
            'duration': duration,
            'exit_code': -1
        })
        print(f"\n[ERROR] Test timed out after 60 seconds")

    except Exception as e:
        duration = time.time() - start_time
        status = "ERROR"
        failed_tests += 1
        results.append({
            'name': test_name,
            'file': test_file,
            'status': status,
            'duration': duration,
            'exit_code': -1
        })
        print(f"\n[ERROR] Exception running test: {str(e)}")

    # Small delay between tests
    time.sleep(1)

# Print summary
print("\n\n" + "=" * 70)
print("TEST SUMMARY")
print("=" * 70)
print(f"Total tests: {total_tests}")
print(f"Passed: {passed_tests}")
print(f"Failed: {failed_tests}")
print(f"Success rate: {(passed_tests/total_tests)*100:.1f}%")
print()

# Print detailed results
print("Detailed Results:")
print("-" * 70)
for result in results:
    status_symbol = "[OK]" if result['status'] == "PASSED" else "[FAIL]"
    print(f"{status_symbol} {result['name']:30} {result['duration']:6.2f}s  {result['status']}")

print("\n" + "=" * 70)
if failed_tests == 0:
    print("ALL TESTS PASSED!")
    print("=" * 70)
    sys.exit(0)
else:
    print(f"SOME TESTS FAILED ({failed_tests}/{total_tests})")
    print("=" * 70)
    sys.exit(1)
