param([string]$Exe = (Join-Path $PSScriptRoot 'dist\EnvelopeStudio\EnvelopeStudio.exe'))
$ErrorActionPreference = 'Stop'
$Exe = (Resolve-Path -LiteralPath $Exe).Path
$classes = 'HKCU:\Software\Classes'
$prog = 'EnvelopeStudio.Document'
function Set-DefaultValue($path, $value) {
    New-Item -Path $path -Force | Out-Null
    Set-Item -Path $path -Value $value
}
Set-DefaultValue "$classes\$prog" 'Envelope Studio document'
Set-DefaultValue "$classes\$prog\DefaultIcon" ('"' + $Exe + '",0')
$docIcon = Join-Path (Split-Path $Exe) '_internal\resources\document.ico'
if (Test-Path $docIcon) { Set-DefaultValue "$classes\$prog\DefaultIcon" ('"' + $docIcon + '",0') }
Set-DefaultValue "$classes\$prog\shell\open\command" ('"' + $Exe + '" "%1"')
# Register Open With without overwriting an existing default association.
$key = "$classes\.envlp\OpenWithProgids"
New-Item -Path $key -Force | Out-Null
New-ItemProperty -Path $key -Name $prog -Value '' -PropertyType String -Force | Out-Null
if (-not (Get-Item "$classes\.envlp").GetValue('')) { Set-Item "$classes\.envlp" -Value $prog }
Write-Host 'Registered for this user. If necessary, right-click a .envlp file > Open with > Choose another app > Always.'
