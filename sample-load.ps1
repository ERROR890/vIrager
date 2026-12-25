[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$ErrorActionPreference = 'Stop'
$previous = @{}
$windowsProcesses = @('System', 'Memory Compression', 'dwm')
while ($true) {
    $current = @{}
    # Compute deltas by PID and creation time. Formatted counter instances can
    # retain a different process's baseline when equal names get renumbered.
    $cpu = @(foreach ($process in Get-CimInstance -ClassName Win32_PerfRawData_PerfProc_Process) {
        if ($process.IDProcess -eq 0) { continue }
        $key = "$($process.IDProcess):$($process.ElapsedTime)"
        $current[$key] = $process
        if (!$previous.ContainsKey($key)) { continue }
        $last = $previous[$key]
        $elapsed = [double]$process.Timestamp_Sys100NS - [double]$last.Timestamp_Sys100NS
        $used = [double]$process.PercentProcessorTime - [double]$last.PercentProcessorTime
        $isWindows = $windowsProcesses -contains ($process.Name -split '#', 2)[0]
        if ($elapsed -gt 0 -and ($used -gt 0 -or $isWindows)) {
            @{
                IDProcess = $process.IDProcess
                Name = $process.Name
                PercentProcessorTime = if ($used -gt 0) { 100.0 * $used / $elapsed } else { 0.0 }
            }
        }
    })
    $gpu = @(Get-CimInstance -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine |
        Where-Object UtilizationPercentage -gt 0 |
        Select-Object Name, UtilizationPercentage)
    if ($previous.Count) {
        @{ cpu = $cpu; gpu = $gpu } | ConvertTo-Json -Compress -Depth 3
    }
    $previous = $current
    Start-Sleep -Milliseconds 1000
}
