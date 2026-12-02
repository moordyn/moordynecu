param([string]$SourceDir = $PSScriptRoot, [string]$ToolBin = '')
$ErrorActionPreference = 'Stop'
if (!$ToolBin) {
    $cmd = Get-Command avr-gcc.exe -ErrorAction SilentlyContinue
    if ($cmd) {$ToolBin = Split-Path $cmd.Source}
    else {
        $pkg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter avr-gcc.exe -Recurse -ErrorAction SilentlyContinue |
            Where-Object {$_.FullName -like '*ZakKemble.avr-gcc*'} | Select-Object -First 1
        if (!$pkg) {throw 'AVR-GCC missing; specify -ToolBin'}
        $ToolBin = $pkg.Directory.FullName
    }
}
$src = Join-Path $SourceDir 'core'
if (!(Test-Path $src -PathType Container)) {$src = $SourceDir}
$out = Join-Path $SourceDir 'build-config-audit'
New-Item -ItemType Directory -Force $out | Out-Null
$elf = Join-Path $out 'GF01_CONFIG_AUDIT_NOT_FOR_FLASH.elf'
$map = Join-Path $out 'GF01_CONFIG_AUDIT.map'
$gcc = Join-Path $ToolBin 'avr-gcc.exe'
& $gcc -mmcu=atmega162 -std=c99 -Os -Wall -Wextra -Werror -fstack-usage (Join-Path $src 'passive_main.c') (Join-Path $src 'avr_spi.c') -o $elf "-Wl,-Map,$map"
if ($LASTEXITCODE -ne 0) {throw 'AVR build failed'}
$sections = & (Join-Path $ToolBin 'avr-size.exe') -A $elf
if ($LASTEXITCODE -ne 0) {throw 'section audit failed'}
$sections | Write-Output
$sizes = @{}
foreach ($line in $sections) {
    if ($line -match '^\s*(\.[\w.]+)\s+(\d+)\s+\d+\s*$') {$sizes[$Matches[1]] = [int]$Matches[2]}
}
if (!$sizes.ContainsKey('.text') -or !$sizes.ContainsKey('.data') -or !$sizes.ContainsKey('.bss')) {throw 'required sections missing'}
$flash = $sizes['.text'] + $sizes['.data']
$sram = $sizes['.data'] + $sizes['.bss']
if ($sizes.ContainsKey('.noinit')) {$sram += $sizes['.noinit']}
if ($flash -gt 0x3bfe -or $sram -gt 512) {throw "audit budget exceeded: flash=$flash SRAM=$sram"}
$unresolved = & (Join-Path $ToolBin 'avr-nm.exe') -u $elf
if ($LASTEXITCODE -ne 0 -or $unresolved) {throw "unresolved symbols: $unresolved"}
& (Join-Path $ToolBin 'avr-objdump.exe') -f $elf
if ($LASTEXITCODE -ne 0) {throw 'ELF inspection failed'}
Write-Output "PASS: config-only audit ELF; flash=$flash static SRAM=$sram; no unresolved symbols"
Write-Output 'NOT FOR FLASH: no adapter package or active CAN implementation.'
