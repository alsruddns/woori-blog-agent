[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repoRoot '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'The project Python virtual environment is missing.'
}

$seoul = [TimeZoneInfo]::FindSystemTimeZoneById('Korea Standard Time')
$nowSeoul = [TimeZoneInfo]::ConvertTime([DateTimeOffset]::Now, $seoul)
$hour = $nowSeoul.AddMinutes(-$nowSeoul.Minute).AddSeconds(-$nowSeoul.Second)
$hour = [DateTimeOffset]::new($hour.Year, $hour.Month, $hour.Day, $hour.Hour, 0, 0, $hour.Offset)
$firstHourly = $hour.AddHours(1).LocalDateTime
$firstDispatch = $hour.AddMinutes(5 * ([Math]::Floor($nowSeoul.Minute / 5) + 1)).LocalDateTime
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive

$tasks = @(
    @{ Name = 'Woori Naver General Authoring'; Arguments = '-m woori.naver_hourly tick --blog general';
       Start = $firstHourly; Interval = (New-TimeSpan -Hours 1); TimeLimit = (New-TimeSpan -Minutes 40) },
    @{ Name = 'Woori Naver General Reservation'; Arguments = '-m woori.naver_reservation dispatch';
       Start = $firstDispatch; Interval = (New-TimeSpan -Minutes 5); TimeLimit = (New-TimeSpan -Minutes 4) }
)

foreach ($task in $tasks) {
    if (Get-ScheduledTask -TaskName $task.Name -TaskPath '\' -ErrorAction SilentlyContinue) {
        throw "Task already exists: $($task.Name). Inspect the existing task before replacing it."
    }
}

foreach ($task in $tasks) {
    $action = New-ScheduledTaskAction -Execute $python -Argument $task.Arguments -WorkingDirectory $repoRoot
    $trigger = New-ScheduledTaskTrigger -Once -At $task.Start -RepetitionInterval $task.Interval
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit $task.TimeLimit
    if ($PSCmdlet.ShouldProcess($task.Name, 'Register Naver pilot schedule')) {
        Register-ScheduledTask -TaskName $task.Name -TaskPath '\' -Action $action -Trigger $trigger `
            -Settings $settings -Principal $principal | Out-Null
    }
}
