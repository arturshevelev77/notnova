# Создаёт ярлык «NotNova Browser» на рабочем столе с иконкой NotNova.
# Запуск:  powershell -ExecutionPolicy Bypass -File .\Create-Shortcut.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe  = Join-Path $root 'notnova.exe'
$ico  = Join-Path $root 'notnova.ico'
$ws   = New-Object -ComObject WScript.Shell
$lnk  = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'NotNova Browser.lnk'))
$lnk.TargetPath       = $exe
$lnk.IconLocation     = $ico
$lnk.WorkingDirectory = $root
$lnk.Description      = 'NotNova Browser — Material You, FastProxy, RAM-твики'
$lnk.Save()
Write-Host 'Ярлык «NotNova Browser» создан на рабочем столе.'
