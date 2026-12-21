# Backend Test Suite

Comprehensive test scripts for testing Family Tree backend functionality.

## Test Scripts

### Individual Tests

1. **test_claim_node.py** - Tests claiming and reclaiming person nodes
   - Creates test user
   - Creates unclaimed person
   - Claims person node
   - Verifies claim
   - Tests reclaiming by different user

2. **test_add_parents.py** - Tests adding parents to children
   - Creates child without parents
   - Adds father (parent1)
   - Adds mother (parent2)
   - Creates child with parents from start
   - Tests parent replacement
   - Tests single parent scenarios

3. **test_add_siblings.py** - Tests sibling relationships
   - Creates parents
   - Creates multiple children with same parents
   - Verifies sibling relationships
   - Tests half-siblings (one shared parent)

4. **test_add_spouses.py** - Tests spouse relationships with status
   - Creates person
   - Adds previous spouse
   - Adds current spouse
   - Tests multiple spouses
   - Verifies spouse status (current/previous)
   - Tests polygamy (multiple current spouses)

5. **test_update_profile.py** - Tests updating person profiles
   - Updates basic information (name, location)
   - Updates bio
   - Updates gender
   - Adds birth/death dates
   - Tests multiple field updates
   - Verifies all updates persist

### Master Test Runner

**run_all_tests.py** - Runs all tests and provides summary
- Executes all test scripts in sequence
- Tracks pass/fail status
- Reports timing for each test
- Provides detailed summary

## Running Tests

### Run All Tests
```bash
cd backend
python.exe tests/run_all_tests.py
```

### Run Individual Test
```bash
cd backend
python.exe tests/test_claim_node.py
python.exe tests/test_add_parents.py
python.exe tests/test_add_siblings.py
python.exe tests/test_add_spouses.py
python.exe tests/test_update_profile.py
```

## Requirements

- Neo4j database running on localhost:7687
- Backend dependencies installed (requirements.txt)
- Database 'familytree' created (run init_db.py first)

## Test Data

All tests create temporary test data. Each test:
- Creates its own test persons/users
- Tests specific functionality
- Leaves data in database (can be cleaned up manually)

## Output

Tests provide detailed output including:
- Step-by-step progress
- Created IDs
- Verification results
- Pass/fail status
- Execution time

## Exit Codes

- 0: All tests passed
- 1: One or more tests failed
- -1: Test timeout or error
