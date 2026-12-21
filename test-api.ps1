# Family Tree API Test Script
# Run this after starting the backend to test the database and privacy features

Write-Host "=== Family Tree API Test Suite ===" -ForegroundColor Cyan
Write-Host ""

$baseUrl = "http://localhost:5000/api"

# Function to make API calls
function Test-Endpoint {
    param(
        [string]$Method,
        [string]$Endpoint,
        [string]$Description,
        [object]$Body = $null
    )

    Write-Host "Testing: $Description" -ForegroundColor Yellow
    Write-Host "  $Method $Endpoint" -ForegroundColor Gray

    try {
        $params = @{
            Uri = "$baseUrl$Endpoint"
            Method = $Method
            ContentType = "application/json"
        }

        if ($Body) {
            $params.Body = ($Body | ConvertTo-Json)
        }

        $response = Invoke-RestMethod @params
        Write-Host "  ✓ Success" -ForegroundColor Green
        return $response
    } catch {
        Write-Host "  ✗ Failed: $($_.Exception.Message)" -ForegroundColor Red
        return $null
    }
}

# Test 1: Health Check
Write-Host "`n--- Test 1: Health Check ---" -ForegroundColor Cyan
$health = Test-Endpoint -Method GET -Endpoint "/health" -Description "API Health Check"
if ($health) {
    Write-Host "  Status: $($health.status)" -ForegroundColor Green
}

# Test 2: Get All Persons (should work even if empty)
Write-Host "`n--- Test 2: Get All Persons ---" -ForegroundColor Cyan
$allPersons = Test-Endpoint -Method GET -Endpoint "/persons" -Description "Get all persons"
if ($allPersons) {
    Write-Host "  Found $($allPersons.Count) person(s)" -ForegroundColor Green
}

# Test 3: Search Persons (Privacy-Aware)
Write-Host "`n--- Test 3: Search Persons (Privacy-Aware) ---" -ForegroundColor Cyan
$publicPersons = Test-Endpoint -Method GET -Endpoint "/persons/search" -Description "Search public persons only"
if ($publicPersons -ne $null) {
    Write-Host "  Found $($publicPersons.Count) public person(s)" -ForegroundColor Green
}

# Test 4: Create Test Person
Write-Host "`n--- Test 4: Create Test Person ---" -ForegroundColor Cyan
$newPerson = @{
    firstName = "Test"
    lastName = "User"
    birthday = "1990-01-15"
    gender = "Male"
    location = "Test City"
    isPrivate = $false
}
$createdPerson = Test-Endpoint -Method POST -Endpoint "/persons" -Description "Create test person" -Body $newPerson

if ($createdPerson) {
    Write-Host "  Created person ID: $($createdPerson.id)" -ForegroundColor Green
    Write-Host "  Name: $($createdPerson.firstName) $($createdPerson.lastName)" -ForegroundColor Green
    Write-Host "  Privacy: $($createdPerson.isPrivate)" -ForegroundColor Green

    $testPersonId = $createdPerson.id

    # Test 5: Get Person by ID
    Write-Host "`n--- Test 5: Get Person by ID ---" -ForegroundColor Cyan
    $person = Test-Endpoint -Method GET -Endpoint "/persons/$testPersonId" -Description "Get person by ID"

    # Test 6: Search Should Include Person
    Write-Host "`n--- Test 6: Verify Person in Search Results ---" -ForegroundColor Cyan
    $searchResult = Test-Endpoint -Method GET -Endpoint "/persons/search" -Description "Search persons"
    if ($searchResult) {
        $found = $searchResult | Where-Object { $_.id -eq $testPersonId }
        if ($found) {
            Write-Host "  ✓ Person found in search results" -ForegroundColor Green
        } else {
            Write-Host "  ✗ Person NOT found in search results" -ForegroundColor Red
        }
    }

    # Test 7: Register Test User (for privacy toggle)
    Write-Host "`n--- Test 7: Register Test User ---" -ForegroundColor Cyan
    $newUser = @{
        email = "test@example.com"
        password = "testpass123"
        firstName = "Test"
        lastName = "User"
        birthday = "1990-01-15"
    }
    $createdUser = Test-Endpoint -Method POST -Endpoint "/auth/register" -Description "Register test user" -Body $newUser

    if ($createdUser) {
        Write-Host "  Created user ID: $($createdUser.id)" -ForegroundColor Green
        $testUserId = $createdUser.id

        # Update person to be claimed by user
        Write-Host "`n--- Test 8: Claim Person for User ---" -ForegroundColor Cyan
        $updateData = @{
            claimedBy = $testUserId
        }
        $updatedPerson = Test-Endpoint -Method PUT -Endpoint "/persons/$testPersonId" -Description "Claim person" -Body $updateData

        if ($updatedPerson) {
            Write-Host "  ✓ Person claimed by user" -ForegroundColor Green

            # Test 9: Toggle Privacy (First Time - Enable)
            Write-Host "`n--- Test 9: Toggle Privacy (Enable) ---" -ForegroundColor Cyan
            $privacyToggle = @{
                userId = $testUserId
            }
            $toggledPerson = Test-Endpoint -Method POST -Endpoint "/persons/$testPersonId/toggle-privacy" -Description "Enable privacy" -Body $privacyToggle

            if ($toggledPerson) {
                Write-Host "  Privacy Status: $($toggledPerson.person.isPrivate)" -ForegroundColor Green
                Write-Host "  Message: $($toggledPerson.message)" -ForegroundColor Green

                # Test 10: Verify Person Hidden from Search
                Write-Host "`n--- Test 10: Verify Person Hidden from Public Search ---" -ForegroundColor Cyan
                Start-Sleep -Seconds 1
                $searchAfterPrivate = Test-Endpoint -Method GET -Endpoint "/persons/search" -Description "Search public persons"
                if ($searchAfterPrivate -ne $null) {
                    $found = $searchAfterPrivate | Where-Object { $_.id -eq $testPersonId }
                    if (-not $found) {
                        Write-Host "  ✓ Person correctly hidden from search" -ForegroundColor Green
                    } else {
                        Write-Host "  ✗ Person still visible in search (should be hidden)" -ForegroundColor Red
                    }
                }

                # Test 11: Verify Person Visible with includePrivate=true
                Write-Host "`n--- Test 11: Verify Person Visible with includePrivate Flag ---" -ForegroundColor Cyan
                $searchWithPrivate = Test-Endpoint -Method GET -Endpoint "/persons/search?includePrivate=true" -Description "Search including private"
                if ($searchWithPrivate -ne $null) {
                    $found = $searchWithPrivate | Where-Object { $_.id -eq $testPersonId }
                    if ($found) {
                        Write-Host "  ✓ Person found when includePrivate=true" -ForegroundColor Green
                    } else {
                        Write-Host "  ✗ Person NOT found even with includePrivate=true" -ForegroundColor Red
                    }
                }

                # Test 12: Toggle Privacy Again (Disable)
                Write-Host "`n--- Test 12: Toggle Privacy (Disable) ---" -ForegroundColor Cyan
                $toggledAgain = Test-Endpoint -Method POST -Endpoint "/persons/$testPersonId/toggle-privacy" -Description "Disable privacy" -Body $privacyToggle

                if ($toggledAgain) {
                    Write-Host "  Privacy Status: $($toggledAgain.person.isPrivate)" -ForegroundColor Green
                    Write-Host "  Message: $($toggledAgain.message)" -ForegroundColor Green
                }
            }
        }
    }

    # Cleanup
    Write-Host "`n--- Cleanup: Delete Test Person ---" -ForegroundColor Cyan
    $deleted = Test-Endpoint -Method DELETE -Endpoint "/persons/$testPersonId" -Description "Delete test person"
    if ($deleted) {
        Write-Host "  ✓ Test person deleted" -ForegroundColor Green
    }
}

# Final Summary
Write-Host "`n" -NoNewline
Write-Host "=" * 60 -ForegroundColor Cyan
Write-Host "TEST SUITE COMPLETED" -ForegroundColor Cyan
Write-Host "=" * 60 -ForegroundColor Cyan
Write-Host ""
Write-Host "Check the backend logs for detailed request/response information" -ForegroundColor Yellow
Write-Host "including privacy change notifications!" -ForegroundColor Yellow
Write-Host ""
