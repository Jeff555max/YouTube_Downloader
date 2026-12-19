# Создаёт ярлык «Video Downloader» на рабочем столе.
# Путь берётся от расположения этого скрипта, поэтому проект можно разместить в любой папке.
$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$exePath = Join-Path $projectDir "dist\VideoDownloader\VideoDownloader.exe"
$workDir = Split-Path -Parent $exePath
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "Video Downloader.lnk"

if (-not (Test-Path -LiteralPath $exePath)) {
    Write-Error "VideoDownloader.exe not found: $exePath"
    exit 1
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $exePath
$shortcut.WorkingDirectory = $workDir
$shortcut.Description = "Video Downloader - YouTube, RuTube, VK"
$shortcut.Save()

Write-Host "Shortcut created: $shortcutPath -> $exePath"
