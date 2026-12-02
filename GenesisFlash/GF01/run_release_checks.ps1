param(
    [Parameter(Mandatory=$true)][string]$RollbackDir,
    [Parameter(Mandatory=$true)][string]$LegacyModel,
    [Parameter(Mandatory=$true)][string]$Reference,
    [Parameter(Mandatory=$true)][string]$BackupA,
    [Parameter(Mandatory=$true)][string]$BackupB,
    [Parameter(Mandatory=$true)][string]$BackupHash
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
function RunPython {
    & python @args
    if ($LASTEXITCODE -ne 0) {throw "Offline check failed: $($args[0])"}
}
$hostCodec = Join-Path $root 'host\host_codec.py'
if (!(Test-Path $hostCodec)) {$hostCodec = Join-Path $root 'host_codec.py'}
& (Join-Path $root 'build_config_audit.ps1')
$elf = Join-Path $root 'build-config-audit\GF01_CONFIG_AUDIT_NOT_FOR_FLASH.elf'
$out = Join-Path $root 'release-audit'
RunPython (Join-Path $root 'audit_layout.py') $elf --reference $Reference
RunPython $hostCodec
RunPython (Join-Path $root 'release_preflight.py') $elf $RollbackDir $out
RunPython (Join-Path $root 'verify_rollback_model.py') $RollbackDir $LegacyModel $Reference $BackupA $BackupB $BackupHash
RunPython (Join-Path $root 'test_update_protocol.py')
RunPython (Join-Path $root 'test_legacy_bridge.py')
RunPython (Join-Path $root 'qualification.py') (Join-Path $out 'GF01_R4_NOT_FOR_FLASH.application.bin') --report (Join-Path $out 'qualification-mock.json')
Write-Output 'PASS: consolidated offline release checks. No USB access, no firmware installed.'
