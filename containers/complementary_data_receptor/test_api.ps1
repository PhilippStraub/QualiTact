# Test script for complementary_data_receptor API

Write-Host "Testing Complementary Data Receptor API..." -ForegroundColor Green
Write-Host ""

$baseUrl = "http://localhost:8010"

# Test 1: Health Check
Write-Host "1. Testing Health Check..." -ForegroundColor Yellow
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/health" -Method Get
    Write-Host "Health Status: $($response.response.health[0].status)" -ForegroundColor Green
    Write-Host "MongoDB: $($response.response.health[0].mongodb)" -ForegroundColor Cyan
    Write-Host "RabbitMQ: $($response.response.health[0].rabbitmq)" -ForegroundColor Cyan
    Write-Host "Semantic Model Provider: $($response.response.health[0].semantic_model_provider)" -ForegroundColor Cyan
} catch {
    Write-Host "Error: $_" -ForegroundColor Red
}
Write-Host ""

# Test 2: Update Tactic Definition
Write-Host "2. Testing Update Tactic Definition..." -ForegroundColor Yellow
$tacticId = "Caching"
$tacticUpdate = @{
    name = "Caching"
    definition = "Store frequently accessed data in a temporary storage to reduce access time and improve performance."
    definitionReferences = @(1, 2, 3)
    plantUML = "@startuml`nAlice -> Cache: Request Data`nCache --> Alice: Return Data`n@enduml"
} | ConvertTo-Json

try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/$tacticId/definition" -Method Put -Body $tacticUpdate -ContentType "application/json"
    Write-Host "Response: $($response.message)" -ForegroundColor Green
} catch {
    Write-Host "Error: $_" -ForegroundColor Red
}
Write-Host ""

# Test 3: Add Tactic Example
Write-Host "3. Testing Add Tactic Example..." -ForegroundColor Yellow
$example = @{
    title = "Redis Caching Example"
    language = "python"
    code = "import redis`nr = redis.Redis(host='localhost', port=6379)`nr.set('key', 'value')`nvalue = r.get('key')"
} | ConvertTo-Json

try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/$tacticId/examples" -Method Post -Body $example -ContentType "application/json"
    Write-Host "Response: $($response.message)" -ForegroundColor Green
    Write-Host "Example ID: $($response.id)" -ForegroundColor Cyan
    $exampleId = $response.id
} catch {
    Write-Host "Error: $_" -ForegroundColor Red
}
Write-Host ""

# Test 4: Update Tactic Example
Write-Host "4. Testing Update Tactic Example..." -ForegroundColor Yellow
if ($exampleId) {
    $exampleUpdate = @{
        title = "Redis Caching Example (Updated)"
        code = "import redis`nr = redis.Redis(host='localhost', port=6379, db=0)`nr.set('key', 'updated_value', ex=3600)`nvalue = r.get('key')"
    } | ConvertTo-Json

    try {
        $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/$tacticId/examples/$exampleId" -Method Put -Body $exampleUpdate -ContentType "application/json"
        Write-Host "Response: $($response.message)" -ForegroundColor Green
    } catch {
        Write-Host "Error: $_" -ForegroundColor Red
    }
}
Write-Host ""

# Test 5: Delete Tactic Example
Write-Host "5. Testing Delete Tactic Example..." -ForegroundColor Yellow
if ($exampleId) {
    try {
        $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/$tacticId/examples/$exampleId" -Method Delete
        Write-Host "Response: $($response.message)" -ForegroundColor Green
    } catch {
        Write-Host "Error: $_" -ForegroundColor Red
    }
}
Write-Host ""

# Test 6: Update Quality Attribute Definition
Write-Host "6. Testing Update Quality Attribute Definition..." -ForegroundColor Yellow
$qaId = "Security"
$qaUpdate = @{
    name = "Security"
    definition = "The degree to which a system protects information and data so that unauthorized access or modifications are prevented."
    definitionReferences = @("ISO25010", "doi:10.1234/5678")
} | ConvertTo-Json

try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/quality-attributes/$qaId/definition" -Method Put -Body $qaUpdate -ContentType "application/json"
    Write-Host "Response: $($response.message)" -ForegroundColor Green
} catch {
    Write-Host "Error: $_" -ForegroundColor Red
}
Write-Host ""

Write-Host "Testing completed!" -ForegroundColor Green
