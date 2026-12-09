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
Set-DefaultValue "$classes\$prog\shell" 'open'
Set-DefaultValue "$classes\$prog\shell\print\command" ('"' + $Exe + '" --print "%1"')
New-ItemProperty -Path "$classes\$prog\shell\print" -Name MultiSelectModel -Value 'Single' -PropertyType String -Force | Out-Null
# Register Open With without overwriting an existing default association.
$key = "$classes\.envlp\OpenWithProgids"
New-Item -Path $key -Force | Out-Null
New-ItemProperty -Path $key -Name $prog -Value '' -PropertyType String -Force | Out-Null
if (-not (Get-Item "$classes\.envlp").GetValue('')) { Set-Item "$classes\.envlp" -Value $prog }
$templateProg = 'EnvelopeStudio.Template'
Set-DefaultValue "$classes\$templateProg" 'Envelope Studio template'
Set-DefaultValue "$classes\$templateProg\DefaultIcon" ('"' + $Exe + '",0')
if (Test-Path $docIcon) { Set-DefaultValue "$classes\$templateProg\DefaultIcon" ('"' + $docIcon + '",0') }
Set-DefaultValue "$classes\$templateProg\shell\open\command" ('"' + $Exe + '" "%1"')
$key = "$classes\.envlpt\OpenWithProgids"
New-Item -Path $key -Force | Out-Null
New-ItemProperty -Path $key -Name $templateProg -Value '' -PropertyType String -Force | Out-Null
if (-not (Get-Item "$classes\.envlpt").GetValue('')) { Set-Item "$classes\.envlpt" -Value $templateProg }
Write-Host 'Registered for this user. If necessary, right-click a .envlp file > Open with > Choose another app > Always.'

# Send To passes selected paths to one invocation rather than launching the print verb per file.
$sendTo = [Environment]::GetFolderPath('SendTo')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $sendTo 'Envelope Studio - Print.lnk'))
$link.TargetPath = $Exe
$link.Arguments = '--print'
$link.WorkingDirectory = Split-Path $Exe
$link.Save()
