$taskJson = aws ecs run-task `
    --cluster pqai-cluster `
    --task-definition pqai-api-task `
    --launch-type FARGATE `
    --network-configuration "awsvpcConfiguration={subnets=[subnet-0fa035826348ed280],securityGroups=[sg-039ee4ef7d800a08e],assignPublicIp=ENABLED}"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to execute AWS CLI command."
    exit 1
}

$task = $taskJson | ConvertFrom-Json
if ($task.failures -and $task.failures.Count -gt 0) {
    Write-Error "AWS returned a successful CLI response, but task launch failed: $($task.failures[0].reason)"
    exit 1
}

if (-not $task.tasks -or $task.tasks.Count -eq 0) {
    Write-Error "No tasks were launched."
    exit 1
}

$taskArn = $task.tasks[0].taskArn
Write-Host "Started task: $taskArn"
