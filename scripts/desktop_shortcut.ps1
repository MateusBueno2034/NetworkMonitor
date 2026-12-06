$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
if (-not (Test-Path -LiteralPath $desktop -PathType Container)) {
    throw "Diretório da Área de Trabalho indisponível."
}
$application = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../dist/NetworkMonitor/NetworkMonitor.exe')).Path
$path = Join-Path $desktop 'NetworkMonitor.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($path)
if ((Test-Path -LiteralPath $path) -and $shortcut.TargetPath -ne $application) {
    throw 'Já existe um atalho NetworkMonitor com outro destino.'
}
$shortcut.TargetPath = $application
$shortcut.WorkingDirectory = Split-Path -Parent $application
$shortcut.IconLocation = "$application,0"
$shortcut.Description = 'Monitor de conectividade e tráfego'
$shortcut.Save()
Get-Item -LiteralPath $path
