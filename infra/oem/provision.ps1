[CmdletBinding()]
param(
    [string]$PublicKeyFile = (Join-Path $PSScriptRoot 'authorized_key.pub'),
    [string]$BuildToolsPath = 'C:\BuildTools',
    [switch]$DisableDefenderRealtime,
    [switch]$OneShotIsolatedTestGuest
)

$ErrorActionPreference = 'Stop'

function Assert-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Run this provisioner from an elevated 64-bit PowerShell session.'
    }
    if (-not [Environment]::Is64BitOperatingSystem -or -not [Environment]::Is64BitProcess) {
        throw 'Provisioning requires 64-bit Windows and 64-bit PowerShell for native WER registry configuration.'
    }
}

function Set-OpenSshAdminKey {
    if (-not (Test-Path -LiteralPath $PublicKeyFile -PathType Leaf)) {
        throw "Public key file not found: $PublicKeyFile. Supply the administrator's public key at this runtime path."
    }

    $key = (Get-Content -LiteralPath $PublicKeyFile -Raw).Trim()
    if ($key -notmatch '^(ssh-(rsa|ed25519)|ecdsa-sha2-nistp\d+)\s+\S+') {
        throw 'Public key file must contain one OpenSSH public key.'
    }

    $capability = Get-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
    if ($capability.State -ne 'Installed') {
        Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
    }

    $sshDirectory = Join-Path $env:ProgramData 'ssh'
    New-Item -ItemType Directory -Path $sshDirectory -Force | Out-Null
    $authorizedKeys = Join-Path $sshDirectory 'administrators_authorized_keys'
    Set-Content -LiteralPath $authorizedKeys -Value $key -Encoding ascii
    & icacls.exe $authorizedKeys /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Could not set the Administrators authorized_keys ACL.' }

    $configPath = Join-Path $sshDirectory 'sshd_config'
    $config = if (Test-Path -LiteralPath $configPath) { Get-Content -LiteralPath $configPath -Raw } else { '' }
    if ($config -notmatch '(?m)^PubkeyAuthentication\s+yes\s*$') {
        $config += "`r`nPubkeyAuthentication yes`r`n"
    }
    if ($config -notmatch '(?mi)^AuthorizedKeysFile\s+__PROGRAMDATA__/ssh/administrators_authorized_keys\s*$') {
        $config += "`r`nMatch Group administrators`r`n    AuthorizedKeysFile __PROGRAMDATA__/ssh/administrators_authorized_keys`r`n"
    }
    Set-Content -LiteralPath $configPath -Value $config -Encoding ascii

    Set-Service -Name sshd -StartupType Automatic
    if ((Get-Service -Name sshd).Status -ne 'Running') { Start-Service -Name sshd }
    if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' `
            -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 | Out-Null
    }
}

function Install-X86BuildTools {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path -LiteralPath $vswhere) {
        $installation = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if ($installation) { return }
    }

    $installer = Join-Path $env:TEMP 'vs_BuildTools.exe'
    Invoke-WebRequest -Uri 'https://aka.ms/vs/17/release/vs_BuildTools.exe' -OutFile $installer
    $arguments = @(
        '--quiet', '--wait', '--norestart', '--nocache',
        '--installPath', $BuildToolsPath,
        '--add', 'Microsoft.VisualStudio.Workload.VCTools',
        '--includeRecommended'
    )
    $process = Start-Process -FilePath $installer -ArgumentList $arguments -Wait -PassThru
    if ($process.ExitCode -notin @(0, 3010)) { throw "Visual Studio Build Tools installer failed with exit code $($process.ExitCode)." }
}

Assert-Administrator
if ($DisableDefenderRealtime -and -not $OneShotIsolatedTestGuest) {
    throw 'Defender real-time scanning can only be disabled with -OneShotIsolatedTestGuest on an isolated disposable guest.'
}
Set-OpenSshAdminKey

& powercfg.exe /hibernate off
& powercfg.exe /change standby-timeout-ac 0
& powercfg.exe /change standby-timeout-dc 0

Install-X86BuildTools

$dumpDirectory = Join-Path $env:ProgramData 'MapGIS\Dumps'
New-Item -ItemType Directory -Path $dumpDirectory -Force | Out-Null
$dumpKey = 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps'
New-Item -Path $dumpKey -Force | Out-Null
New-ItemProperty -Path $dumpKey -Name DumpFolder -PropertyType ExpandString -Value $dumpDirectory -Force | Out-Null
New-ItemProperty -Path $dumpKey -Name DumpType -PropertyType DWord -Value 2 -Force | Out-Null
New-ItemProperty -Path $dumpKey -Name DumpCount -PropertyType DWord -Value 10 -Force | Out-Null

if ($DisableDefenderRealtime) {
    Set-MpPreference -DisableRealtimeMonitoring $true
}

Write-Output 'MapGIS Phase 0 provisioning completed.'
