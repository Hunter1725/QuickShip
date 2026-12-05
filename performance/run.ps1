param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("baseline", "improved")]
    [string]$RunName,
    [ValidateRange(5, 60)]
    [int]$SampleSeconds = 15
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$composePrefix = @(
    "--env-file", "backend/.env",
    "-f", "infrastructure/docker/docker-compose.yml",
    "-f", "performance/compose.yml"
)
$resultsRoot = Join-Path $PSScriptRoot "$RunName-results"
$runId = "{0}-{1}" -f $RunName, [DateTimeOffset]::UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'")
$runDirectory = Join-Path $resultsRoot $runId
$null = New-Item -ItemType Directory -Path $runDirectory -Force

function Invoke-QuickShipCompose {
    param([string[]]$CommandArgs)

    & docker compose @script:composePrefix @CommandArgs
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose failed with exit code $LASTEXITCODE."
    }
}

function Invoke-DatabaseJson {
    param(
        [string]$Service,
        [string]$User,
        [string]$Database,
        [string]$Query
    )

    $result = Invoke-QuickShipCompose -CommandArgs @(
        "exec", "-T", $Service, "psql", "-X", "-q", "-A", "-t",
        "-U", $User, "-d", $Database, "-c", $Query
    )
    return (($result -join "`n") | ConvertFrom-Json)
}

function Get-DatabaseSnapshot {
    $orderingQuery = @"
SELECT json_build_object(
  'query_calls', COALESCE(SUM(calls), 0),
  'active_connections', (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND backend_type = 'client backend'),
  'database_size_bytes', pg_database_size(current_database()),
  'orders', (SELECT count(*) FROM orders),
  'order_items', (SELECT count(*) FROM order_items),
  'outbox_messages', (SELECT count(*) FROM outbox_messages)
)::text
FROM pg_stat_statements
WHERE query NOT ILIKE '%pg_stat_statements%';
"@ -replace "\s+", " "
    $paymentQuery = @"
SELECT json_build_object(
  'query_calls', COALESCE(SUM(calls), 0),
  'active_connections', (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND backend_type = 'client backend'),
  'database_size_bytes', pg_database_size(current_database()),
  'payments', (SELECT count(*) FROM payments),
  'processed_messages', (SELECT count(*) FROM processed_messages),
  'outgoing_events', (SELECT count(*) FROM outgoing_events)
)::text
FROM pg_stat_statements
WHERE query NOT ILIKE '%pg_stat_statements%';
"@ -replace "\s+", " "

    return [ordered]@{
        sampled_at = [DateTimeOffset]::UtcNow.ToString("o")
        ordering = Invoke-DatabaseJson -Service "ordering-db" -User "quickship" -Database "quickship" -Query $orderingQuery
        payment = Invoke-DatabaseJson -Service "payment-db" -User "quickship_payment" -Database "quickship_payment" -Query $paymentQuery
    }
}

function Get-QueueMetrics {
    $jsonLines = Invoke-QuickShipCompose -CommandArgs @(
        "exec", "-T", "local-workflow", "python", "/performance/queue_metrics.py"
    )
    return (($jsonLines -join "`n") | ConvertFrom-Json)
}

function Get-ContainerMetrics {
    $lines = & docker stats --no-stream --format "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}"
    if ($LASTEXITCODE -ne 0) {
        throw "docker stats failed with exit code $LASTEXITCODE."
    }
    return @(
        foreach ($line in $lines) {
            $parts = $line -split "\|", 4
            if ($parts.Count -eq 4) {
                [ordered]@{
                    container = $parts[0]
                    cpu_percent = $parts[1].TrimEnd("%")
                    memory_usage = $parts[2]
                    memory_percent = $parts[3].TrimEnd("%")
                }
            }
        }
    )
}

Push-Location $repoRoot
try {
    if (-not (Test-Path -LiteralPath "backend/.env")) {
        throw "Copy backend/.env.example to backend/.env before running the performance test."
    }

    $baseUrl = "http://127.0.0.1:8000/api/v1"
    $orderList = Invoke-RestMethod -Uri "$baseUrl/orders?limit=1" -TimeoutSec 10
    if ($orderList.orders.Count -gt 0) {
        $loadOrderId = [string]$orderList.orders[0].order_id
    } else {
        $seedBody = @{
            customer_id = "11111111-1111-4111-8111-111111111111"
            currency = "USD"
            shipping_address = @{
                recipient_name = "QuickShip Load Test"
                line1 = "100 Performance Avenue"
                city = "Da Nang"
                postal_code = "550000"
                country_code = "VN"
            }
        } | ConvertTo-Json -Depth 5
        $seedOrder = Invoke-RestMethod -Method Post -Uri "$baseUrl/orders" -ContentType "application/json" -Body $seedBody -TimeoutSec 10
        $loadOrderId = [string]$seedOrder.order_id
    }

    Invoke-QuickShipCompose -CommandArgs @(
        "exec", "-T", "ordering-db", "psql", "-X", "-q", "-U", "quickship", "-d", "quickship",
        "-c", "CREATE EXTENSION IF NOT EXISTS pg_stat_statements;"
    ) | Out-Null
    Invoke-QuickShipCompose -CommandArgs @(
        "exec", "-T", "payment-db", "psql", "-X", "-q", "-U", "quickship_payment", "-d", "quickship_payment",
        "-c", "CREATE EXTENSION IF NOT EXISTS pg_stat_statements;"
    ) | Out-Null

    $datasetBefore = Get-DatabaseSnapshot
    $datasetBefore | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDirectory "dataset-before.json") -Encoding utf8

    Invoke-QuickShipCompose -CommandArgs @(
        "exec", "-T", "ordering-db", "psql", "-X", "-q", "-U", "quickship", "-d", "quickship",
        "-c", "SELECT pg_stat_statements_reset();"
    ) | Out-Null
    Invoke-QuickShipCompose -CommandArgs @(
        "exec", "-T", "payment-db", "psql", "-X", "-q", "-U", "quickship_payment", "-d", "quickship_payment",
        "-c", "SELECT pg_stat_statements_reset();"
    ) | Out-Null

    $dockerAllocation = (& docker info --format "{{.NCPU}}|{{.MemTotal}}") -split "\|"
    $commit = (& git rev-parse HEAD).Trim()
    $workingTreeDirty = [bool](& git status --porcelain)
    $scriptHash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $PSScriptRoot "load/orders.js")).Hash
    $environment = [ordered]@{
        run_id = $runId
        run_name = $RunName
        started_at = [DateTimeOffset]::UtcNow.ToString("o")
        source_commit = $commit
        working_tree_dirty = $workingTreeDirty
        load_script_sha256 = $scriptHash
        host_os = [Environment]::OSVersion.VersionString
        host_processor_identifier = $env:PROCESSOR_IDENTIFIER
        host_logical_processors = [Environment]::ProcessorCount
        docker_allocated_cpus = [int]$dockerAllocation[0]
        docker_allocated_memory_bytes = [long]$dockerAllocation[1]
        dataset_before = $datasetBefore
        load_profile = @{
            warmup = "2 minutes at 5 VUs"
            steady = "10 minutes at 20 VUs"
            burst = "3 minutes at 30 VUs (1.5x steady; Docker allocation: 12 CPUs, 8 GiB)"
            recovery = "5 minutes at 5 VUs"
            transition_seconds = 3
            traffic_mix = "5 GET order, 2 create, 2 add item, 1 submit per 10 iterations per VU"
            sample_interval_seconds = $SampleSeconds
        }
    }
    $environment | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $runDirectory "environment.json") -Encoding utf8

    $startEpochMs = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $containerRunDirectory = "/performance/$RunName-results/$runId"
    $composeArguments = @(
        "compose", "--env-file", "backend/.env",
        "-f", "infrastructure/docker/docker-compose.yml",
        "-f", "performance/compose.yml",
        "--profile", "performance",
        "run", "--rm",
        "-e", "LOADTEST_ORDER_ID=$loadOrderId",
        "-e", "PERF_START_EPOCH_MS=$startEpochMs",
        "loadtest", "run",
        "--out", "json=$containerRunDirectory/raw.ndjson",
        "--summary-export", "$containerRunDirectory/summary.json",
        "/performance/load/orders.js"
    )

    $stdout = Join-Path $runDirectory "k6.stdout.txt"
    $stderr = Join-Path $runDirectory "k6.stderr.txt"
    $metricsPath = Join-Path $runDirectory "resource-samples.jsonl"
    $loadProcess = Start-Process -FilePath "docker.exe" -ArgumentList $composeArguments -WorkingDirectory $repoRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr

    while (-not $loadProcess.HasExited) {
        try {
            $sample = [ordered]@{
                sampled_at = [DateTimeOffset]::UtcNow.ToString("o")
                databases = Get-DatabaseSnapshot
                queues = Get-QueueMetrics
                containers = Get-ContainerMetrics
            }
            $jsonLine = ($sample | ConvertTo-Json -Depth 10 -Compress) + [Environment]::NewLine
            [System.IO.File]::AppendAllText($metricsPath, $jsonLine, [System.Text.UTF8Encoding]::new($false))
        } catch {
            $warningLine = "{0} sampler_error={1}{2}" -f [DateTimeOffset]::UtcNow.ToString("o"), $_.Exception.Message, [Environment]::NewLine
            [System.IO.File]::AppendAllText((Join-Path $runDirectory "sampler-errors.txt"), $warningLine, [System.Text.UTF8Encoding]::new($false))
        }
        Start-Sleep -Seconds $SampleSeconds
        $loadProcess.Refresh()
    }

    $loadProcess.WaitForExit()
    $datasetAfter = Get-DatabaseSnapshot
    $datasetAfter | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDirectory "dataset-after.json") -Encoding utf8
    $runnerSummary = [ordered]@{
        run_id = $runId
        finished_at = [DateTimeOffset]::UtcNow.ToString("o")
        k6_exit_code = $loadProcess.ExitCode
        run_directory = $runDirectory
        dataset_after = $datasetAfter
    }
    $runnerSummary | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $runDirectory "runner-summary.json") -Encoding utf8
    Write-Output "Results saved to $runDirectory (k6 exit code $($loadProcess.ExitCode))."
    if ($loadProcess.ExitCode -ne 0) {
        exit $loadProcess.ExitCode
    }
} finally {
    Pop-Location
}
