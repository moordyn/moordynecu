param([string]$SourceDir = $PSScriptRoot, [string]$ToolBin = '')
$ErrorActionPreference = 'Stop'
if (!$ToolBin) {
    $cmd = Get-Command avr-gcc.exe -ErrorAction SilentlyContinue
    if ($cmd) { $ToolBin = Split-Path $cmd.Source }
    else {
        $pkg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter avr-gcc.exe -Recurse -ErrorAction SilentlyContinue |
            Where-Object {$_.FullName -like '*ZakKemble.avr-gcc*'} | Select-Object -First 1
        if (!$pkg) { throw 'AVR-GCC not found; specify -ToolBin' }
        $ToolBin = $pkg.Directory.FullName
    }
}
$gcc = Join-Path $ToolBin 'avr-gcc.exe'
$size = Join-Path $ToolBin 'avr-size.exe'
$nm = Join-Path $ToolBin 'avr-nm.exe'
$objdump = Join-Path $ToolBin 'avr-objdump.exe'
$src = Join-Path $SourceDir 'core'
if (!(Test-Path $src -PathType Container)) {$src = $SourceDir}
$out = Join-Path $SourceDir 'build-link-audit'
New-Item -ItemType Directory -Force $out | Out-Null
function Run-Tool([string]$exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "$exe failed: $LASTEXITCODE" }
}
Run-Tool $gcc @('--version')
$objs = @()
foreach ($name in @('framing','rx_core','avr_spi','lifecycle')) {
    $o = Join-Path $out "$name.o"
    Run-Tool $gcc @('-mmcu=atmega162','-std=c99','-Os','-ffreestanding','-Wall','-Wextra','-Werror','-c',(Join-Path $src "$name.c"),'-o',$o)
    $objs += $o
}
# Deliberately inert executable: no adapter access or live command dispatch.
$stub = Join-Path $out 'audit_main.c'
Set-Content -Encoding ascii $stub 'int main(void) { for (;;) {} }'
$elf = Join-Path $out 'GF01_LINK_AUDIT_NOT_FOR_FLASH.elf'
$map = Join-Path $out 'GF01_LINK_AUDIT.map'
Run-Tool $gcc (@('-mmcu=atmega162','-Os','-Wl,--no-gc-sections',"-Wl,-Map,$map",$stub) + $objs + @('-o',$elf))
Run-Tool $objdump @('-f',$elf)
Run-Tool $size @('-A',$elf)
$unresolved = & $nm -u $elf
if ($LASTEXITCODE -ne 0 -or $unresolved) {throw "Unresolved symbols: $unresolved"}
$symbols = & $nm $elf
if ($LASTEXITCODE -ne 0) {throw 'symbol inspection failed'}
foreach ($sym in @('gf_feed','rx_poll','gf_spi_exchange','gf_submit')) {
    if (!($symbols -match "\b$sym$")) {throw "Missing module symbol: $sym"}
}
Write-Output 'PASS: all four modules retained and linked; no unresolved symbols; inert ELF only'
