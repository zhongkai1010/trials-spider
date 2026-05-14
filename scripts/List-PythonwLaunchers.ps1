#Requires -Version 5.1
param(
    # 不进入「输入 PID 终止」交互（计划任务、管道、stdin 重定向时使用）
    [switch] $NoWait
)
<#
.SYNOPSIS
    列出 scripts 目录树中通过 pythonw 启动的 .bat 与入口脚本、运行中 PID 等。

.DESCRIPTION
    扫描 scripts 下所有文件名含 pythonw 的 .bat；从 cd /d "%~dp0..." 解析相对路径以定位入口脚本；
    从 start ... pythonw "..." 解析 apps\...\main.py。若 cd 行格式不符则回退为「.bat 所在目录向上两级」
    （与本仓库现有 run_*_pythonw.bat 一致）。
    通过 Win32_Process 枚举 pythonw.exe，将命令行中出现的入口脚本绝对路径与各行配置匹配，输出运行中 PID。

    列出后可输入 PID 终止进程（多个用英文逗号分隔）；仅按回车则退出脚本。自动化请加 -NoWait。
    若双击 .ps1 窗口仍一闪而过，请双击同目录 List-PythonwLaunchers.cmd（末尾 pause）。
#>
$ErrorActionPreference = 'Stop'

function Test-CanInteractiveReadHost {
    if ($NoWait) {
        return $false
    }
    if ($Host.Name -ne 'ConsoleHost') {
        return $false
    }
    try {
        if ([Console]::IsInputRedirected) {
            return $false
        }
    }
    catch {
    }
    return $true
}

function Get-PythonwProcessRows {
    try {
        return @(Get-CimInstance -ClassName Win32_Process -Filter "Name = 'pythonw.exe'" -ErrorAction Stop |
            Select-Object ProcessId, CommandLine)
    }
    catch {
        Write-Warning "无法查询 Win32_Process（pythonw.exe）: $($_.Exception.Message)"
        return @()
    }
}

function Get-PidsMatchingMainPath {
    param(
        [object[]] $PythonwProcesses,
        [string] $MainScriptFullPath,
        [string] $PythonEntryRel
    )
    if (-not $PythonwProcesses) {
        return @()
    }
    $needleFull = if (-not [string]::IsNullOrWhiteSpace($MainScriptFullPath)) {
        $MainScriptFullPath.Replace('/', '\')
    }
    else {
        ''
    }
    $needleRel = if (-not [string]::IsNullOrWhiteSpace($PythonEntryRel)) {
        $PythonEntryRel.Trim().Replace('/', '\')
    }
    else {
        ''
    }
    if (-not $needleFull -and -not $needleRel) {
        return @()
    }
    $found = New-Object System.Collections.Generic.List[int]
    foreach ($proc in $PythonwProcesses) {
        $cl = $proc.CommandLine
        if ([string]::IsNullOrWhiteSpace($cl)) {
            continue
        }
        $hay = $cl.Replace('/', '\')
        $hit = $false
        if ($needleFull -and ($hay.IndexOf($needleFull, [StringComparison]::OrdinalIgnoreCase) -ge 0)) {
            $hit = $true
        }
        elseif ($needleRel -and ($hay.IndexOf($needleRel, [StringComparison]::OrdinalIgnoreCase) -ge 0)) {
            $hit = $true
        }
        if ($hit) {
            $found.Add([int]$proc.ProcessId) | Out-Null
        }
    }
    return @($found | Sort-Object -Unique)
}

function Resolve-BatCdTarget {
    param(
        [string] $BatPath,
        [string] $BatDirectory
    )
    $m = Select-String -LiteralPath $BatPath -Pattern 'cd\s+/d\s+"%~dp0([^"]*)"' | Select-Object -First 1
    if (-not $m) {
        return $null
    }
    $tail = $m.Matches[0].Groups[1].Value.Trim()
    if ([string]::IsNullOrWhiteSpace($tail)) {
        return (Resolve-Path -LiteralPath $BatDirectory).Path
    }
    $p = $BatDirectory
    foreach ($seg in ($tail -split '\\')) {
        if ($seg -eq '..') {
            $p = Split-Path -Parent $p
        }
        elseif (-not [string]::IsNullOrWhiteSpace($seg)) {
            $p = Join-Path $p $seg
        }
    }
    return (Resolve-Path -LiteralPath $p).Path
}

$scriptsRoot = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$repoRoot = (Resolve-Path (Join-Path $scriptsRoot '..')).Path

$bats = Get-ChildItem -LiteralPath $scriptsRoot -Recurse -File -Filter '*pythonw*.bat' |
Sort-Object FullName

if (-not $bats) {
    Write-Host "未在 $scriptsRoot 下找到 *pythonw*.bat" -ForegroundColor Yellow
    exit 0
}

$pythonwProcs = Get-PythonwProcessRows

$rows = foreach ($f in $bats) {
    $batDir = $f.DirectoryName
    $work = Resolve-BatCdTarget -BatPath $f.FullName -BatDirectory $batDir
    if (-not $work) {
        $work = (Resolve-Path (Join-Path $batDir '..' '..')).Path
    }
    $py = Select-String -LiteralPath $f.FullName -Pattern 'pythonw\s+"([^"]+)"' | Select-Object -First 1
    $entry = if ($py) { $py.Matches[0].Groups[1].Value } else { '' }
    $repoNorm = $repoRoot.TrimEnd('\')
    $full = $f.FullName
    if ($full.StartsWith($repoNorm, [StringComparison]::OrdinalIgnoreCase)) {
        $relBat = $full.Substring($repoNorm.Length).TrimStart('\')
    }
    else {
        $relBat = $full
    }
    $mainFull = if ($entry) {
        try {
            [System.IO.Path]::GetFullPath((Join-Path $work $entry))
        }
        catch {
            ''
        }
    }
    else {
        ''
    }
    $pids = @(Get-PidsMatchingMainPath -PythonwProcesses $pythonwProcs -MainScriptFullPath $mainFull -PythonEntryRel $entry)
    $pidText = if ($pids.Count -gt 0) { ($pids -join ', ') } else { '-' }
    [PSCustomObject]@{
        BatRelativeToRepo = $relBat
        PythonEntry       = $entry
        RunningPids       = $pidText
    }
}

Write-Host '提示: 若双击 .ps1 仍秒关窗口，请双击 List-PythonwLaunchers.cmd。自动化请加 -NoWait。' -ForegroundColor DarkGray
Write-Host "仓库根: $repoRoot" -ForegroundColor Cyan
Write-Host "scripts 根目录: $scriptsRoot" -ForegroundColor Cyan
Write-Host "已枚举 pythonw.exe 进程数: $($pythonwProcs.Count)" -ForegroundColor Cyan
Write-Host ""
$rows | Format-Table -AutoSize `
    @{ Label = '批处理相对仓库根'; Expression = { $_.BatRelativeToRepo } }, `
    @{ Label = '入口脚本'; Expression = { $_.PythonEntry } }, `
    @{ Label = '运行中PID'; Expression = { $_.RunningPids } }
Write-Host ""
Write-Host '导出示例: .\List-PythonwLaunchers.ps1 | Export-Csv -Encoding UTF8 pythonw-launchers.csv (表头为英文属性名)' -ForegroundColor DarkGray

if (Test-CanInteractiveReadHost) {
    Write-Host ''
    while ($true) {
        $s = Read-Host '输入要终止的 PID（多个用英文逗号分隔；仅回车退出）'
        if ([string]::IsNullOrWhiteSpace($s)) {
            break
        }
        foreach ($part in ($s -split ',')) {
            $t = $part.Trim()
            if ($t -notmatch '^\d+$') {
                Write-Host ('跳过非数字: ' + $t) -ForegroundColor Yellow
                continue
            }
            $id = [int]$t
            if ($id -eq $PID) {
                Write-Host '不能终止当前 PowerShell 进程自身。' -ForegroundColor Yellow
                continue
            }
            try {
                $proc = Get-Process -Id $id -ErrorAction Stop
                $nm = $proc.ProcessName
                Stop-Process -Id $id -Force -ErrorAction Stop
                Write-Host ('已终止 PID ' + $id + ' (' + $nm + ')') -ForegroundColor Green
            }
            catch {
                Write-Host ('PID ' + $id + ' 失败: ' + $_.Exception.Message) -ForegroundColor Red
            }
        }
    }
}
