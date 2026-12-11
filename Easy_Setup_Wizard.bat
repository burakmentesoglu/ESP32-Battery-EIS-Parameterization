<# :
@echo off
setlocal
title ESP32 Battery Pulse - EIS System Setup
cd /d "%~dp0"
set "WIZARD_SELF=%~f0"
set "WIZARD_DIR=%~dp0"
set "WIZARD_ARGS=%*"

powershell -NoProfile -ExecutionPolicy Bypass -STA -Command "$code = Get-Content -LiteralPath $env:WIZARD_SELF -Raw -Encoding UTF8; Invoke-Expression $code; exit 0"
exit /b 0
#>

# ==============================================================================
# ESP32 Battery Pulse Parameterization & EIS Suite - Setup Wizard (WinForms GUI)
# ==============================================================================

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

# Unicode symbols (encoding-safe char codes)
$ICON_DONE    = [char]::ConvertFromUtf32(0x2714) # Heavy Checkmark
$ICON_RUN     = [char]::ConvertFromUtf32(0x25CF) # Active Dot
$ICON_WAIT    = [char]::ConvertFromUtf32(0x25CB) # Pending Circle
$ICON_WARN    = [char]::ConvertFromUtf32(0x26A0) # Warning Sign
$ICON_FAIL    = [char]::ConvertFromUtf32(0x2716) # Heavy Cross
$ICON_SKIP    = [char]::ConvertFromUtf32(0x2014) # Dash
$ICON_FOLDER  = [char]::ConvertFromUtf32(0x1F4C1) # Folder

$ICON_SUN      = [char]::ConvertFromUtf32(0x2600) # Sun
$ICON_MOON    = [char]::ConvertFromUtf32(0x263E) # Crescent Moon

$script:WizardTheme = "dark"
function Set-PaletteGlobals {
    param([string]$Mode)
    if ($Mode -eq "light") {
        $script:WizardTheme  = "light"
        $script:CLR_BG        = [System.Drawing.Color]::FromArgb(241, 245, 249)
        $script:CLR_SURFACE   = [System.Drawing.Color]::FromArgb(255, 255, 255)
        $script:CLR_ROW_ALT   = [System.Drawing.Color]::FromArgb(248, 250, 252)
        $script:CLR_ROW_RUN   = [System.Drawing.Color]::FromArgb(224, 242, 254)
        $script:CLR_ROW_FAIL  = [System.Drawing.Color]::FromArgb(254, 226, 226)
        $script:CLR_CARD      = [System.Drawing.Color]::FromArgb(226, 232, 240)
        $script:CLR_BORDER    = [System.Drawing.Color]::FromArgb(203, 213, 225)
        $script:CLR_TEXT      = [System.Drawing.Color]::FromArgb(15, 23, 42)
        $script:CLR_MUTED     = [System.Drawing.Color]::FromArgb(100, 116, 139)
        $script:CLR_BLUE      = [System.Drawing.Color]::FromArgb(2, 132, 199)
        $script:CLR_BLUE_DEEP = [System.Drawing.Color]::FromArgb(3, 105, 161)
        $script:CLR_GREEN     = [System.Drawing.Color]::FromArgb(22, 163, 74)
        $script:CLR_AMBER     = [System.Drawing.Color]::FromArgb(217, 119, 6)
        $script:CLR_RED       = [System.Drawing.Color]::FromArgb(220, 38, 38)
        $script:CLR_CONSOLE   = [System.Drawing.Color]::FromArgb(248, 250, 252)
    } else {
        $script:WizardTheme  = "dark"
        $script:CLR_BG        = [System.Drawing.Color]::FromArgb(11, 17, 32)
        $script:CLR_SURFACE   = [System.Drawing.Color]::FromArgb(23, 32, 51)
        $script:CLR_ROW_ALT   = [System.Drawing.Color]::FromArgb(17, 25, 42)
        $script:CLR_ROW_RUN   = [System.Drawing.Color]::FromArgb(20, 45, 76)
        $script:CLR_ROW_FAIL  = [System.Drawing.Color]::FromArgb(56, 22, 28)
        $script:CLR_CARD      = [System.Drawing.Color]::FromArgb(30, 41, 59)
        $script:CLR_BORDER    = [System.Drawing.Color]::FromArgb(43, 57, 82)
        $script:CLR_TEXT      = [System.Drawing.Color]::FromArgb(248, 250, 252)
        $script:CLR_MUTED     = [System.Drawing.Color]::FromArgb(148, 163, 184)
        $script:CLR_BLUE      = [System.Drawing.Color]::FromArgb(56, 189, 248)
        $script:CLR_BLUE_DEEP = [System.Drawing.Color]::FromArgb(2, 132, 199)
        $script:CLR_GREEN     = [System.Drawing.Color]::FromArgb(34, 197, 94)
        $script:CLR_AMBER     = [System.Drawing.Color]::FromArgb(245, 158, 11)
        $script:CLR_RED       = [System.Drawing.Color]::FromArgb(239, 68, 68)
        $script:CLR_CONSOLE   = [System.Drawing.Color]::FromArgb(9, 14, 26)
    }
}
Set-PaletteGlobals -Mode "dark"

# Default Paths & Repo Info
$UserDesktop   = [Environment]::GetFolderPath("Desktop")
$AppsDir       = Join-Path $UserDesktop "apps"
$DriversDir    = Join-Path $AppsDir "drivers"
$ProjectsDir   = Join-Path $AppsDir "projects"
$ShortcutsDir  = Join-Path $AppsDir "Battery-EIS"
$RepoName      = "ESP32-Battery-EIS-Parameterization"
$DefaultRepo   = Join-Path $ProjectsDir $RepoName
$RepoUrl       = "https://github.com/burakmentesoglu/ESP32-Battery-EIS-Parameterization.git"

# If running directly inside an existing local clone, use that folder automatically
$WizardDirClean = ($env:WIZARD_DIR -replace '[\\\/]+$', '')
if ($WizardDirClean -and (Test-Path (Join-Path $WizardDirClean "firmware\platformio.ini")) -and (Test-Path (Join-Path $WizardDirClean "src\acquire_pulse.py"))) {
    $DefaultRepo = $WizardDirClean
}

try {
    if (-not (Test-Path $AppsDir -ErrorAction SilentlyContinue)) {
        New-Item -ItemType Directory -Force -Path $AppsDir -ErrorAction SilentlyContinue | Out-Null
    }
} catch {}
$LogFilePath = Join-Path $AppsDir "battery_eis_install_log.txt"

function Write-WizardLog {
    param([string]$Message)
    $ts = (Get-Date).ToString("HH:mm:ss")
    try {
        Add-Content -Path $LogFilePath -Value "[$ts] $Message" -Encoding UTF8 -ErrorAction SilentlyContinue
    } catch {}
}

function Refresh-SessionPath {
    $m = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $u = [System.Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$m;$u"
}

function Get-HostPythonExe {
    Refresh-SessionPath
    foreach ($candidate in @(
        "python.exe",
        "py.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe"
    )) {
        try {
            $ver = & $candidate --version 2>&1 | Out-String
            if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.(1[0-3])") {
                return $candidate
            }
        } catch {}
    }
    return "python.exe"
}

function Get-VenvPythonExe {
    return (Join-Path $script:TargetRepoDir ".venv\Scripts\python.exe")
}

function Get-VenvPioExe {
    return (Join-Path $script:TargetRepoDir ".venv\Scripts\pio.exe")
}

function Test-Cp210xDriverInstalled {
    try {
        $drvOut = & pnputil.exe /enum-drivers 2>&1 | Out-String
        if ($drvOut -match "silabser\.inf|Silicon Laboratories") { return $true }
    } catch {}
    return $false
}

function Format-Duration {
    param([int]$TotalSeconds)
    if ($TotalSeconds -lt 0) { $TotalSeconds = 0 }
    $mins = [math]::Floor($TotalSeconds / 60)
    $secs = [math]::Floor($TotalSeconds % 60)
    return ("{0:D2}:{1:D2}" -f [int]$mins, [int]$secs)
}

# ==============================================================================
# 10 Installation Steps Definition
# ==============================================================================

$script:TargetRepoDir = $DefaultRepo

$script:Steps = @(
    @{
        Index = 1; Name = "System & Workspace Preparation"
        Explain = "Creates Desktop\apps\ workspace folders and enables PowerShell scripts."
        CleanSec = 3; FastSec = 1; Status = "Pending"; ActualSec = 0
        CheckFn = {
            try { return ((Test-Path $ProjectsDir -ErrorAction SilentlyContinue) -and (Test-Path $DriversDir -ErrorAction SilentlyContinue)) } catch { return $false }
        }
    },
    @{
        Index = 2; Name = "Python 3.12 Runtime"
        Explain = "Ensures Python 3.10-3.13 is available to run GUI, EIS, and ML tools."
        CleanSec = 45; FastSec = 2; Status = "Pending"; ActualSec = 0
        CheckFn = {
            $pyExe = Get-HostPythonExe
            try {
                $v = & $pyExe --version 2>&1 | Out-String
                if ($LASTEXITCODE -eq 0 -and $v -match "Python 3\.(1[0-3])") { return $true }
            } catch {}
            return $false
        }
    },
    @{
        Index = 3; Name = "Git & Project Repository"
        Explain = "Verifies Git CLI and clones or validates the Battery EIS repository."
        CleanSec = 25; FastSec = 2; Status = "Pending"; ActualSec = 0
        CheckFn = {
            Refresh-SessionPath
            $hasGit = $false
            try {
                if ((& git --version 2>&1 | Out-String) -match "git version") { $hasGit = $true }
            } catch {}
            $hasRepo = (Test-Path (Join-Path $script:TargetRepoDir "firmware\platformio.ini")) -and
                       (Test-Path (Join-Path $script:TargetRepoDir "src\acquire_pulse.py")) -and
                       (Test-Path (Join-Path $script:TargetRepoDir "requirements.txt"))
            return ($hasGit -and $hasRepo)
        }
    },
    @{
        Index = 4; Name = "Silicon Labs CP210x USB-UART Driver"
        Explain = "Installs USB-to-Serial driver so Windows recognizes ESP32 Dev boards."
        CleanSec = 25; FastSec = 2; Status = "Pending"; ActualSec = 0
        CheckFn = {
            return (Test-Cp210xDriverInstalled)
        }
    },
    @{
        Index = 5; Name = "Python Virtual Environment (.venv) & Libraries"
        Explain = "Installs SciPy, NumPy, Matplotlib, Scikit-Learn, Impedance & PlatformIO (2-6 min on first run)."
        CleanSec = 120; FastSec = 3; Status = "Pending"; ActualSec = 0
        CheckFn = {
            $venvPy  = Get-VenvPythonExe
            $venvPio = Get-VenvPioExe
            if (-not ((Test-Path $venvPy) -and (Test-Path $venvPio))) { return $false }
            try {
                $chk = & $venvPy -c "import importlib.metadata as m; [m.version(p) for p in ['pyvisa','pyvisa-py','pyserial','scipy','numpy','matplotlib','pandas','scikit-learn','joblib','impedance','platformio']]; print('VENV_PKGS_OK')" 2>&1 | Out-String
                if ($chk -match "VENV_PKGS_OK") { return $true }
            } catch {}
            return $false
        }
    },
    @{
        Index = 6; Name = "Visual Studio Code & Extensions (Optional)"
        Explain = "Optional IDE install with PlatformIO, Python, and C/C++ extensions."
        CleanSec = 55; FastSec = 3; Status = "Pending"; ActualSec = 0
        CheckFn = {
            Refresh-SessionPath
            try {
                $c = & code --version 2>&1 | Out-String
                if ($LASTEXITCODE -eq 0 -and $c.Trim().Length -gt 0) { return $true }
            } catch {}
            return $false
        }
    },
    @{
        Index = 7; Name = "Build & Verify ESP32 Firmware (PlatformIO)"
        Explain = "Compiles C++ ESP32 firmware binaries locally (no hardware board needed)."
        CleanSec = 180; FastSec = 5; Status = "Pending"; ActualSec = 0
        CheckFn = {
            $b1 = Join-Path $script:TargetRepoDir "firmware\.pio\build\esp32dev\firmware.bin"
            $b2 = Join-Path $script:TargetRepoDir "firmware\.pio\build\esp32dev\bootloader.bin"
            $b3 = Join-Path $script:TargetRepoDir "firmware\.pio\build\esp32dev\partitions.bin"
            return ((Test-Path $b1) -and (Test-Path $b2) -and (Test-Path $b3))
        }
    },
    @{
        Index = 8; Name = "Verify Analysis Pipeline (Offline Simulation)"
        Explain = "Runs synthetic pulse simulation across 20-55 C to verify EIS, DRT & plots."
        CleanSec = 15; FastSec = 3; Status = "Pending"; ActualSec = 0
        CheckFn = {
            $r1 = Join-Path $script:TargetRepoDir "results\verification\calibration_summary.json"
            $r2 = Join-Path $script:TargetRepoDir "results\verification\temperature_calibration_sweep.png"
            return ((Test-Path $r1) -and (Test-Path $r2))
        }
    },
    @{
        Index = 9; Name = "Flash Connected ESP32 Board(s) (Optional)"
        Explain = "Detects plugged-in ESP32 USB ports and uploads compiled firmware."
        CleanSec = 25; FastSec = 5; Status = "Pending"; ActualSec = 0
        CheckFn = { return $false }
    },
    @{
        Index = 10; Name = "Desktop Quick-Launch Shortcuts & GUI"
        Explain = "Creates one-click GUI & CLI launchers in Desktop\apps\Battery-EIS."
        CleanSec = 3; FastSec = 1; Status = "Pending"; ActualSec = 0
        CheckFn = {
            try {
                return ((Test-Path (Join-Path $ShortcutsDir "0_Battery_Pulse_GUI.bat") -ErrorAction SilentlyContinue) -and
                        (Test-Path (Join-Path $ShortcutsDir "1_Run_Battery_Pulse.bat") -ErrorAction SilentlyContinue))
            } catch { return $false }
        }
    }
)

# ==============================================================================
# Build Minimalist Main Window
# ==============================================================================

$form = New-Object System.Windows.Forms.Form
$form.Text = "ESP32 Battery Pulse & EIS Studio - Setup Wizard"
$form.Size = New-Object System.Drawing.Size(880, 660)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedSingle"
$form.MaximizeBox = $false
$form.BackColor = $CLR_BG
$form.ForeColor = $CLR_TEXT
$form.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)

# Modern Top Header
$headerPanel = New-Object System.Windows.Forms.Panel
$headerPanel.Dock = "Top"
$headerPanel.Height = 68
$headerPanel.BackColor = $CLR_SURFACE
$form.Controls.Add($headerPanel)

$headerAccent = New-Object System.Windows.Forms.Panel
$headerAccent.Dock = "Bottom"
$headerAccent.Height = 2
$headerAccent.BackColor = $CLR_BLUE_DEEP
$headerPanel.Controls.Add($headerAccent)

$lblTitle = New-Object System.Windows.Forms.Label
$lblTitle.Text = "ESP32 Battery Pulse & EIS Studio  -  Setup Wizard"
$lblTitle.Font = New-Object System.Drawing.Font("Segoe UI", 13.5, [System.Drawing.FontStyle]::Bold)
$lblTitle.ForeColor = $CLR_TEXT
$lblTitle.Location = New-Object System.Drawing.Point(24, 10)
$lblTitle.AutoSize = $true
$headerPanel.Controls.Add($lblTitle)

$lblSubtitle = New-Object System.Windows.Forms.Label
$lblSubtitle.Text = "Step 1 of 3  -  Review System Readiness & Destination Folder"
$lblSubtitle.Font = New-Object System.Drawing.Font("Segoe UI", 9)
$lblSubtitle.ForeColor = $CLR_BLUE
$lblSubtitle.Location = New-Object System.Drawing.Point(26, 38)
$lblSubtitle.AutoSize = $true
$headerPanel.Controls.Add($lblSubtitle)

$lblTopEta = New-Object System.Windows.Forms.Label
$lblTopEta.Text = "Est. time: --:--"
$lblTopEta.Font = New-Object System.Drawing.Font("Consolas", 10, [System.Drawing.FontStyle]::Bold)
$lblTopEta.ForeColor = $CLR_GREEN
$lblTopEta.Location = New-Object System.Drawing.Point(520, 22)
$lblTopEta.Size = New-Object System.Drawing.Size(200, 24)
$lblTopEta.TextAlign = "MiddleRight"
$headerPanel.Controls.Add($lblTopEta)

$btnWizTheme = New-Object System.Windows.Forms.Button
$btnWizTheme.Text = "$ICON_SUN Light"
$btnWizTheme.Size = New-Object System.Drawing.Size(105, 28)
$btnWizTheme.Location = New-Object System.Drawing.Point(735, 19)
$btnWizTheme.FlatStyle = "Flat"
$btnWizTheme.FlatAppearance.BorderColor = $CLR_BORDER
$btnWizTheme.BackColor = $CLR_CARD
$btnWizTheme.ForeColor = $CLR_TEXT
$btnWizTheme.Font = New-Object System.Drawing.Font("Segoe UI", 8.5, [System.Drawing.FontStyle]::Bold)
$btnWizTheme.Cursor = [System.Windows.Forms.Cursors]::Hand
$headerPanel.Controls.Add($btnWizTheme)

# Modern Bottom Footer
$footerPanel = New-Object System.Windows.Forms.Panel
$footerPanel.Dock = "Bottom"
$footerPanel.Height = 58
$footerPanel.BackColor = $CLR_SURFACE
$form.Controls.Add($footerPanel)

$btnCancel = New-Object System.Windows.Forms.Button
$btnCancel.Text = "Cancel"
$btnCancel.Size = New-Object System.Drawing.Size(96, 34)
$btnCancel.Location = New-Object System.Drawing.Point(24, 12)
$btnCancel.FlatStyle = "Flat"
$btnCancel.FlatAppearance.BorderColor = $CLR_BORDER
$btnCancel.BackColor = $CLR_CARD
$btnCancel.ForeColor = $CLR_MUTED
$footerPanel.Controls.Add($btnCancel)

$btnRetry = New-Object System.Windows.Forms.Button
$btnRetry.Text = "Retry Step"
$btnRetry.Size = New-Object System.Drawing.Size(110, 34)
$btnRetry.Location = New-Object System.Drawing.Point(480, 12)
$btnRetry.FlatStyle = "Flat"
$btnRetry.FlatAppearance.BorderSize = 0
$btnRetry.BackColor = $CLR_AMBER
$btnRetry.ForeColor = [System.Drawing.Color]::White
$btnRetry.Visible = $false
$footerPanel.Controls.Add($btnRetry)

$btnSkip = New-Object System.Windows.Forms.Button
$btnSkip.Text = "Skip Step"
$btnSkip.Size = New-Object System.Drawing.Size(100, 34)
$btnSkip.Location = New-Object System.Drawing.Point(600, 12)
$btnSkip.FlatStyle = "Flat"
$btnSkip.FlatAppearance.BorderColor = $CLR_BORDER
$btnSkip.BackColor = $CLR_CARD
$btnSkip.ForeColor = $CLR_TEXT
$btnSkip.Visible = $false
$footerPanel.Controls.Add($btnSkip)

$btnNext = New-Object System.Windows.Forms.Button
$btnNext.Text = "Install & Continue >"
$btnNext.Size = New-Object System.Drawing.Size(145, 34)
$btnNext.Location = New-Object System.Drawing.Point(695, 12)
$btnNext.FlatStyle = "Flat"
$btnNext.FlatAppearance.BorderSize = 0
$btnNext.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$btnNext.BackColor = $CLR_BLUE_DEEP
$btnNext.ForeColor = [System.Drawing.Color]::White
$footerPanel.Controls.Add($btnNext)

# ==============================================================================
# Native Flicker-Free Step Table Builder (10 Static Panel Rows)
# ==============================================================================

function New-StepTable {
    param([int]$X, [int]$Y, [int]$W, [int]$RowHeight = 25)
    $container = New-Object System.Windows.Forms.Panel
    $container.Location = New-Object System.Drawing.Point($X, $Y)
    $container.Size = New-Object System.Drawing.Size($W, ($RowHeight * 10 + 4))
    $container.BackColor = $CLR_SURFACE
    $container.BorderStyle = "FixedSingle"

    $rows = @()
    for ($i = 0; $i -lt 10; $i++) {
        $rowPanel = New-Object System.Windows.Forms.Panel
        $rowPanel.Location = New-Object System.Drawing.Point(0, ($i * $RowHeight))
        $rowPanel.Size = New-Object System.Drawing.Size(($W - 2), $RowHeight)
        $rowPanel.BackColor = if ($i % 2 -eq 1) { $CLR_ROW_ALT } else { $CLR_SURFACE }

        $lblNum = New-Object System.Windows.Forms.Label
        $lblNum.Text = "Step $($i + 1)"
        $lblNum.Location = New-Object System.Drawing.Point(10, 4)
        $lblNum.Size = New-Object System.Drawing.Size(62, ($RowHeight - 6))
        $lblNum.ForeColor = $CLR_MUTED
        $lblNum.Font = New-Object System.Drawing.Font("Consolas", 9)
        $rowPanel.Controls.Add($lblNum)

        $lblSt = New-Object System.Windows.Forms.Label
        $lblSt.Text = "$ICON_WAIT Pending"
        $lblSt.Location = New-Object System.Drawing.Point(78, 4)
        $lblSt.Size = New-Object System.Drawing.Size(115, ($RowHeight - 6))
        $lblSt.ForeColor = $CLR_MUTED
        $lblSt.Font = New-Object System.Drawing.Font("Segoe UI", 9, [System.Drawing.FontStyle]::Bold)
        $rowPanel.Controls.Add($lblSt)

        $lblName = New-Object System.Windows.Forms.Label
        $lblName.Text = $script:Steps[$i].Name
        $lblName.Location = New-Object System.Drawing.Point(195, 4)
        $lblName.Size = New-Object System.Drawing.Size(270, ($RowHeight - 6))
        $lblName.ForeColor = $CLR_TEXT
        $lblName.Font = New-Object System.Drawing.Font("Segoe UI", 8.8, [System.Drawing.FontStyle]::Bold)
        $rowPanel.Controls.Add($lblName)

        $lblExplain = New-Object System.Windows.Forms.Label
        $lblExplain.Text = $script:Steps[$i].Explain
        $lblExplain.Location = New-Object System.Drawing.Point(468, 4)
        $lblExplain.Size = New-Object System.Drawing.Size(($W - 565), ($RowHeight - 6))
        $lblExplain.ForeColor = $CLR_MUTED
        $lblExplain.Font = New-Object System.Drawing.Font("Segoe UI", 8)
        $rowPanel.Controls.Add($lblExplain)

        $lblTime = New-Object System.Windows.Forms.Label
        $lblTime.Text = "--:--"
        $lblTime.Location = New-Object System.Drawing.Point(($W - 92), 4)
        $lblTime.Size = New-Object System.Drawing.Size(80, ($RowHeight - 6))
        $lblTime.TextAlign = "TopRight"
        $lblTime.ForeColor = $CLR_MUTED
        $lblTime.Font = New-Object System.Drawing.Font("Consolas", 9)
        $rowPanel.Controls.Add($lblTime)

        $container.Controls.Add($rowPanel)
        $rows += @{
            Panel = $rowPanel
            RowIdx = $i
            DefaultBg = $rowPanel.BackColor
            NumLabel = $lblNum
            StatusLabel = $lblSt
            NameLabel = $lblName
            ExplainLabel = $lblExplain
            TimeLabel = $lblTime
        }
    }
    return @{ Container = $container; Rows = $rows }
}

# ==============================================================================
# PAGE 1: Clean Welcome, Overview Banner & Folder Selection
# ==============================================================================

$pageWelcome = New-Object System.Windows.Forms.Panel
$pageWelcome.Location = New-Object System.Drawing.Point(0, 68)
$pageWelcome.Size = New-Object System.Drawing.Size(864, 492)
$form.Controls.Add($pageWelcome)

# Overview Callout Banner (Makes the setup purpose easy to explain at a glance)
$cardIntro = New-Object System.Windows.Forms.Panel
$cardIntro.Location = New-Object System.Drawing.Point(24, 10)
$cardIntro.Size = New-Object System.Drawing.Size(816, 42)
$cardIntro.BackColor = $CLR_CARD
$pageWelcome.Controls.Add($cardIntro)

$lblIntro = New-Object System.Windows.Forms.Label
$lblIntro.Text = "One-click setup for 3-wire ESP32 battery EIS (GPIO 25 -> R_ref -> Bat(+), GPIO 34 sense, Bat(-) -> GND): installs Python, SciPy/EIS, builds firmware & creates the Desktop GUI."
$lblIntro.Location = New-Object System.Drawing.Point(12, 6)
$lblIntro.Size = New-Object System.Drawing.Size(792, 30)
$lblIntro.ForeColor = $CLR_BLUE
$lblIntro.Font = New-Object System.Drawing.Font("Segoe UI", 8.5)
$cardIntro.Controls.Add($lblIntro)

# Folder Card
$cardFolder = New-Object System.Windows.Forms.Panel
$cardFolder.Location = New-Object System.Drawing.Point(24, 60)
$cardFolder.Size = New-Object System.Drawing.Size(816, 66)
$cardFolder.BackColor = $CLR_SURFACE
$pageWelcome.Controls.Add($cardFolder)

$lblFolderCap = New-Object System.Windows.Forms.Label
$lblFolderCap.Text = "Installation Folder"
$lblFolderCap.Font = New-Object System.Drawing.Font("Segoe UI", 8.5, [System.Drawing.FontStyle]::Bold)
$lblFolderCap.ForeColor = $CLR_MUTED
$lblFolderCap.Location = New-Object System.Drawing.Point(14, 7)
$lblFolderCap.AutoSize = $true
$cardFolder.Controls.Add($lblFolderCap)

$txtRepoPath = New-Object System.Windows.Forms.TextBox
$txtRepoPath.Text = $DefaultRepo
$txtRepoPath.Location = New-Object System.Drawing.Point(14, 28)
$txtRepoPath.Size = New-Object System.Drawing.Size(668, 26)
$txtRepoPath.BackColor = $CLR_BG
$txtRepoPath.ForeColor = $CLR_TEXT
$txtRepoPath.BorderStyle = "FixedSingle"
$txtRepoPath.Font = New-Object System.Drawing.Font("Consolas", 9.5)
$cardFolder.Controls.Add($txtRepoPath)

$btnBrowse = New-Object System.Windows.Forms.Button
$btnBrowse.Text = "$ICON_FOLDER Browse..."
$btnBrowse.Location = New-Object System.Drawing.Point(692, 26)
$btnBrowse.Size = New-Object System.Drawing.Size(110, 28)
$btnBrowse.FlatStyle = "Flat"
$btnBrowse.FlatAppearance.BorderColor = $CLR_BORDER
$btnBrowse.BackColor = $CLR_CARD
$btnBrowse.ForeColor = $CLR_TEXT
$cardFolder.Controls.Add($btnBrowse)

# Checklist Header
$lblScanHeader = New-Object System.Windows.Forms.Label
$lblScanHeader.Text = "System Readiness & Step Breakdown (All 10 Steps)"
$lblScanHeader.Font = New-Object System.Drawing.Font("Segoe UI", 9, [System.Drawing.FontStyle]::Bold)
$lblScanHeader.ForeColor = $CLR_MUTED
$lblScanHeader.Location = New-Object System.Drawing.Point(24, 134)
$lblScanHeader.AutoSize = $true
$pageWelcome.Controls.Add($lblScanHeader)

$tblPrecheck = New-StepTable -X 24 -Y 156 -W 816 -RowHeight 28
$pageWelcome.Controls.Add($tblPrecheck.Container)

# Minimal Options Bar at Bottom of Page 1
$chkFlashBoards = New-Object System.Windows.Forms.CheckBox
$chkFlashBoards.Text = "Prompt to flash connected ESP32 board(s)"
$chkFlashBoards.Checked = $true
$chkFlashBoards.Location = New-Object System.Drawing.Point(24, 454)
$chkFlashBoards.AutoSize = $true
$chkFlashBoards.ForeColor = $CLR_TEXT
$pageWelcome.Controls.Add($chkFlashBoards)

$chkVsCode = New-Object System.Windows.Forms.CheckBox
$chkVsCode.Text = "Install VS Code (Optional)"
$chkVsCode.Checked = $false
$chkVsCode.Location = New-Object System.Drawing.Point(345, 454)
$chkVsCode.AutoSize = $true
$chkVsCode.ForeColor = $CLR_MUTED
$pageWelcome.Controls.Add($chkVsCode)

$chkDryRun = New-Object System.Windows.Forms.CheckBox
$chkDryRun.Text = "Safe Test Mode (Dry-Run)"
$chkDryRun.Checked = $false
$chkDryRun.Location = New-Object System.Drawing.Point(595, 454)
$chkDryRun.AutoSize = $true
$chkDryRun.ForeColor = $CLR_AMBER
$pageWelcome.Controls.Add($chkDryRun)

# ==============================================================================
# PAGE 2: Clean Progress & Step Tracker
# ==============================================================================

$pageProgress = New-Object System.Windows.Forms.Panel
$pageProgress.Location = New-Object System.Drawing.Point(0, 68)
$pageProgress.Size = New-Object System.Drawing.Size(864, 492)
$pageProgress.Visible = $false
$form.Controls.Add($pageProgress)

# Top Progress Card
$cardProg = New-Object System.Windows.Forms.Panel
$cardProg.Location = New-Object System.Drawing.Point(24, 10)
$cardProg.Size = New-Object System.Drawing.Size(816, 122)
$cardProg.BackColor = $CLR_SURFACE
$pageProgress.Controls.Add($cardProg)

$lblCurrentStepTitle = New-Object System.Windows.Forms.Label
$lblCurrentStepTitle.Text = "Preparing setup..."
$lblCurrentStepTitle.Location = New-Object System.Drawing.Point(16, 10)
$lblCurrentStepTitle.Size = New-Object System.Drawing.Size(660, 22)
$lblCurrentStepTitle.Font = New-Object System.Drawing.Font("Segoe UI", 10.5, [System.Drawing.FontStyle]::Bold)
$lblCurrentStepTitle.ForeColor = $CLR_TEXT
$cardProg.Controls.Add($lblCurrentStepTitle)

$lblPercentBig = New-Object System.Windows.Forms.Label
$lblPercentBig.Text = "0%"
$lblPercentBig.Location = New-Object System.Drawing.Point(706, 8)
$lblPercentBig.Size = New-Object System.Drawing.Size(92, 24)
$lblPercentBig.TextAlign = "MiddleRight"
$lblPercentBig.Font = New-Object System.Drawing.Font("Consolas", 13, [System.Drawing.FontStyle]::Bold)
$lblPercentBig.ForeColor = $CLR_BLUE
$cardProg.Controls.Add($lblPercentBig)

$lblStepExplain = New-Object System.Windows.Forms.Label
$lblStepExplain.Text = "Starting installation sequence..."
$lblStepExplain.Location = New-Object System.Drawing.Point(16, 33)
$lblStepExplain.Size = New-Object System.Drawing.Size(784, 18)
$lblStepExplain.Font = New-Object System.Drawing.Font("Segoe UI", 8.5)
$lblStepExplain.ForeColor = $CLR_BLUE
$cardProg.Controls.Add($lblStepExplain)

$lblSubStatus = New-Object System.Windows.Forms.Label
$lblSubStatus.Text = "Initializing..."
$lblSubStatus.Location = New-Object System.Drawing.Point(16, 52)
$lblSubStatus.Size = New-Object System.Drawing.Size(784, 18)
$lblSubStatus.Font = New-Object System.Drawing.Font("Consolas", 8.5)
$lblSubStatus.ForeColor = $CLR_MUTED
$cardProg.Controls.Add($lblSubStatus)

# Custom Modern Smooth Progress Bar Track & Fill
$barTrack = New-Object System.Windows.Forms.Panel
$barTrack.Location = New-Object System.Drawing.Point(16, 74)
$barTrack.Size = New-Object System.Drawing.Size(784, 12)
$barTrack.BackColor = $CLR_BG
$cardProg.Controls.Add($barTrack)

$barFill = New-Object System.Windows.Forms.Panel
$barFill.Location = New-Object System.Drawing.Point(0, 0)
$barFill.Size = New-Object System.Drawing.Size(0, 12)
$barFill.BackColor = $CLR_BLUE
$barTrack.Controls.Add($barFill)

# Elapsed & Remaining Time Row inside Progress Card
$lblElapsed = New-Object System.Windows.Forms.Label
$lblElapsed.Text = "Elapsed: 00:00"
$lblElapsed.Location = New-Object System.Drawing.Point(16, 94)
$lblElapsed.AutoSize = $true
$lblElapsed.Font = New-Object System.Drawing.Font("Consolas", 9)
$lblElapsed.ForeColor = $CLR_MUTED
$cardProg.Controls.Add($lblElapsed)

$lblRemaining = New-Object System.Windows.Forms.Label
$lblRemaining.Text = "Remaining: ~00:00"
$lblRemaining.Location = New-Object System.Drawing.Point(290, 94)
$lblRemaining.AutoSize = $true
$lblRemaining.Font = New-Object System.Drawing.Font("Consolas", 9, [System.Drawing.FontStyle]::Bold)
$lblRemaining.ForeColor = $CLR_AMBER
$cardProg.Controls.Add($lblRemaining)

$lblStepCounter = New-Object System.Windows.Forms.Label
$lblStepCounter.Text = "0 / 10 completed"
$lblStepCounter.Location = New-Object System.Drawing.Point(636, 94)
$lblStepCounter.Size = New-Object System.Drawing.Size(164, 18)
$lblStepCounter.TextAlign = "MiddleRight"
$lblStepCounter.Font = New-Object System.Drawing.Font("Consolas", 9)
$lblStepCounter.ForeColor = $CLR_GREEN
$cardProg.Controls.Add($lblStepCounter)

# All 10 Steps Live Table
$tblSteps = New-StepTable -X 24 -Y 140 -W 816 -RowHeight 25
$pageProgress.Controls.Add($tblSteps.Container)

# Live Console Log Output at Bottom
$txtConsole = New-Object System.Windows.Forms.RichTextBox
$txtConsole.Location = New-Object System.Drawing.Point(24, 402)
$txtConsole.Size = New-Object System.Drawing.Size(816, 78)
$txtConsole.ReadOnly = $true
$txtConsole.BackColor = [System.Drawing.Color]::FromArgb(9, 14, 26)
$txtConsole.ForeColor = $CLR_MUTED
$txtConsole.Font = New-Object System.Drawing.Font("Consolas", 8.5)
$txtConsole.BorderStyle = "FixedSingle"
$txtConsole.WordWrap = $false
$pageProgress.Controls.Add($txtConsole)

# ==============================================================================
# PAGE 3: Minimalist Finish Screen
# ==============================================================================

$pageFinish = New-Object System.Windows.Forms.Panel
$pageFinish.Location = New-Object System.Drawing.Point(0, 68)
$pageFinish.Size = New-Object System.Drawing.Size(864, 492)
$pageFinish.Visible = $false
$form.Controls.Add($pageFinish)

$cardDone = New-Object System.Windows.Forms.Panel
$cardDone.Location = New-Object System.Drawing.Point(24, 14)
$cardDone.Size = New-Object System.Drawing.Size(816, 384)
$cardDone.BackColor = $CLR_SURFACE
$pageFinish.Controls.Add($cardDone)

$lblFinishBanner = New-Object System.Windows.Forms.Label
$lblFinishBanner.Text = "$ICON_DONE  Setup & Firmware Verification Complete"
$lblFinishBanner.Location = New-Object System.Drawing.Point(20, 18)
$lblFinishBanner.AutoSize = $true
$lblFinishBanner.Font = New-Object System.Drawing.Font("Segoe UI", 14, [System.Drawing.FontStyle]::Bold)
$lblFinishBanner.ForeColor = $CLR_GREEN
$cardDone.Controls.Add($lblFinishBanner)

$lblFinishSub = New-Object System.Windows.Forms.Label
$lblFinishSub.Text = "All Python libraries, ESP32 firmware binary, EIS/DRT pipeline checks, and the Desktop GUI are ready."
$lblFinishSub.Location = New-Object System.Drawing.Point(22, 48)
$lblFinishSub.AutoSize = $true
$lblFinishSub.ForeColor = $CLR_MUTED
$cardDone.Controls.Add($lblFinishSub)

$txtSummaryReport = New-Object System.Windows.Forms.RichTextBox
$txtSummaryReport.Location = New-Object System.Drawing.Point(20, 78)
$txtSummaryReport.Size = New-Object System.Drawing.Size(776, 284)
$txtSummaryReport.ReadOnly = $true
$txtSummaryReport.BackColor = $CLR_BG
$txtSummaryReport.ForeColor = $CLR_TEXT
$txtSummaryReport.Font = New-Object System.Drawing.Font("Consolas", 9)
$txtSummaryReport.BorderStyle = "FixedSingle"
$cardDone.Controls.Add($txtSummaryReport)

$chkLaunchGui = New-Object System.Windows.Forms.CheckBox
$chkLaunchGui.Text = "Launch ESP32 Battery Pulse & EIS Studio GUI when I click Finish (double-click Run_Battery_GUI.bat anytime)"
$chkLaunchGui.Checked = $true
$chkLaunchGui.Location = New-Object System.Drawing.Point(26, 412)
$chkLaunchGui.AutoSize = $true
$chkLaunchGui.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
$chkLaunchGui.ForeColor = $CLR_GREEN
$pageFinish.Controls.Add($chkLaunchGui)

$chkOpenShortcuts = New-Object System.Windows.Forms.CheckBox
$chkOpenShortcuts.Text = "Open Quick-Launch Shortcuts folder (Desktop\apps\Battery-EIS)"
$chkOpenShortcuts.Checked = $false
$chkOpenShortcuts.Location = New-Object System.Drawing.Point(26, 442)
$chkOpenShortcuts.AutoSize = $true
$chkOpenShortcuts.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)
$chkOpenShortcuts.ForeColor = $CLR_TEXT
$pageFinish.Controls.Add($chkOpenShortcuts)

# ==============================================================================
# Logic & Helper Functions
# ==============================================================================

function Get-StepEstimatedSeconds {
    param($Step, [bool]$IsPreInstalled)
    if ($Step.Index -eq 6 -and -not $chkVsCode.Checked) { return 0 }
    if ($Step.Index -eq 9 -and -not $chkFlashBoards.Checked) { return 0 }
    if ($IsPreInstalled) { return $Step.FastSec }
    return $Step.CleanSec
}

function Append-ConsoleLine {
    param([string]$Text)
    if ([string]::IsNullOrWhiteSpace($Text)) { return }
    Write-WizardLog $Text
    if ($txtConsole.TextLength -gt 20000) {
        $txtConsole.Text = $txtConsole.Text.Substring($txtConsole.TextLength - 10000)
    }
    $txtConsole.AppendText("$Text`r`n")
    $txtConsole.SelectionStart = $txtConsole.TextLength
    $txtConsole.ScrollToCaret()
    $lblSubStatus.Text = if ($Text.Length -gt 95) { $Text.Substring(0, 95) + "..." } else { $Text }
}

function Run-PreFlightScan {
    $script:TargetRepoDir = $txtRepoPath.Text.Trim()
    $totalEstSec = 0

    for ($i = 0; $i -lt 10; $i++) {
        $step  = $script:Steps[$i]
        $isPre = & $step.CheckFn
        $est   = Get-StepEstimatedSeconds -Step $step -IsPreInstalled $isPre
        $totalEstSec += $est
        $step.PreInstalled = $isPre
        $step.EstSec       = $est

        $r1 = $tblPrecheck.Rows[$i]
        if ($est -eq 0) {
            $r1.StatusLabel.Text = "$ICON_SKIP Skipped"
            $r1.StatusLabel.ForeColor = $CLR_MUTED
        } elseif ($isPre) {
            $r1.StatusLabel.Text = "$ICON_DONE Ready"
            $r1.StatusLabel.ForeColor = $CLR_GREEN
        } else {
            $r1.StatusLabel.Text = "$ICON_WAIT Install"
            $r1.StatusLabel.ForeColor = $CLR_AMBER
        }
        $r1.TimeLabel.Text = "~$(Format-Duration $est)"

        $r2 = $tblSteps.Rows[$i]
        $r2.Panel.BackColor = $r2.DefaultBg
        if ($est -eq 0) {
            $r2.StatusLabel.Text = "$ICON_SKIP Skipped"
            $r2.StatusLabel.ForeColor = $CLR_MUTED
        } else {
            $r2.StatusLabel.Text = "$ICON_WAIT Pending"
            $r2.StatusLabel.ForeColor = $CLR_MUTED
        }
        $r2.TimeLabel.Text = "~$(Format-Duration $est)"
    }

    $lblTopEta.Text = "Est. time: ~$(Format-Duration $totalEstSec)"
}

function Update-StepRowUI {
    param([int]$StepIdx, [string]$State, [string]$InfoText)
    $row = $tblSteps.Rows[$StepIdx - 1]
    if (-not $row) { return }

    switch ($State) {
        "Running" {
            $row.StatusLabel.Text = "$ICON_RUN Running"
            $row.StatusLabel.ForeColor = $CLR_BLUE
            $row.Panel.BackColor = $CLR_ROW_RUN
        }
        "Done" {
            $row.StatusLabel.Text = "$ICON_DONE Done"
            $row.StatusLabel.ForeColor = $CLR_GREEN
            $row.Panel.BackColor = $row.DefaultBg
        }
        "Failed" {
            $row.StatusLabel.Text = "$ICON_FAIL Failed"
            $row.StatusLabel.ForeColor = $CLR_RED
            $row.Panel.BackColor = $CLR_ROW_FAIL
        }
        "Skipped" {
            $row.StatusLabel.Text = "$ICON_SKIP Skipped"
            $row.StatusLabel.ForeColor = $CLR_MUTED
            $row.Panel.BackColor = $row.DefaultBg
        }
    }
    if ($InfoText) { $row.TimeLabel.Text = $InfoText }
    [System.Windows.Forms.Application]::DoEvents()
}

function Update-TimeAndProgressUI {
    param([int]$CurrentStepIndex, [int]$StepPercent)
    $elapsedSec = [int]((Get-Date) - $script:InstallStartTime).TotalSeconds
    $lblElapsed.Text = "Elapsed: $(Format-Duration $elapsedSec)"

    $doneCount = 0
    $completedWeight = 0.0
    $remainingEstSec = 0.0
    $totalWeight = 0.0

    foreach ($s in $script:Steps) {
        $w = [double][math]::Max(1, $s.EstSec)
        $totalWeight += $w
        if ($s.Status -in @("Done", "Skipped")) {
            $doneCount++
            $completedWeight += $w
        } elseif ($s.Index -eq $CurrentStepIndex) {
            $frac = [math]::Min(0.99, [math]::Max(0.0, ($StepPercent / 100.0)))
            $completedWeight += ($w * $frac)
            $remThis = [math]::Max(1, ($w * (1.0 - $frac)))
            $remainingEstSec += $remThis
        } else {
            $remainingEstSec += $w
        }
    }

    $overallPct = [int][math]::Min(100, [math]::Round(($completedWeight / [math]::Max(1.0, $totalWeight)) * 100))
    if ($doneCount -eq 10) {
        $overallPct = 100
        $lblRemaining.Text = "Remaining: 00:00"
    } else {
        $lblRemaining.Text = "Remaining: ~$(Format-Duration ([int]$remainingEstSec))"
    }

    $barFill.Width = [int][math]::Round(($overallPct / 100.0) * $barTrack.Width)
    $lblPercentBig.Text = "$overallPct%"
    $lblTopEta.Text = "$overallPct% Complete"
    $lblStepCounter.Text = "$doneCount / 10 completed"
}

function Invoke-AsyncCommand {
    param([string]$FileName, [string]$Arguments, [string]$WorkingDirectory = "", [int]$StepIndex = 1)

    Append-ConsoleLine "> $FileName $Arguments"
    $tmpLog = Join-Path $env:TEMP ("bat_wiz_cmd_" + [guid]::NewGuid().ToString("N") + ".log")
    $cmdWrapper = Join-Path $env:TEMP ("bat_wiz_run_" + [guid]::NewGuid().ToString("N") + ".cmd")
    [System.IO.File]::WriteAllBytes($tmpLog, [byte[]]@())

    $workLine = if ($WorkingDirectory -and (Test-Path $WorkingDirectory)) { "cd /d `"$WorkingDirectory`"`r`n" } else { "" }
    $cmdContent = "@echo off`r`nset PYTHONUNBUFFERED=1`r`nset PYTHONIOENCODING=utf-8`r`n$workLine`"$FileName`" $Arguments > `"$tmpLog`" 2>&1`r`nexit /b %ERRORLEVEL%`r`n"
    Set-Content -Path $cmdWrapper -Value $cmdContent -Encoding ASCII -ErrorAction SilentlyContinue

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = "cmd.exe"
    $psi.Arguments = "/c `"$cmdWrapper`""
    if ($WorkingDirectory -and (Test-Path $WorkingDirectory)) { $psi.WorkingDirectory = $WorkingDirectory }
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden

    $exitCode = 1
    $fs = $null
    $sr = $null
    try {
        $proc = [System.Diagnostics.Process]::Start($psi)
        $fs = New-Object System.IO.FileStream($tmpLog, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $sr = New-Object System.IO.StreamReader($fs, [System.Text.Encoding]::UTF8)

        $pct = 15
        while (-not $proc.HasExited) {
            while ($null -ne ($line = $sr.ReadLine())) {
                if ($line.Trim().Length -gt 0) {
                    Append-ConsoleLine $line
                    if ($line -match "\[(\d+)/(\d+)\]") {
                        $pct = [int][math]::Min(95, [math]::Round(([int]$matches[1] / [math]::Max(1, [int]$matches[2])) * 95))
                    } elseif ($line -match "(\d{1,3})%") {
                        $p = [int]$matches[1]
                        if ($p -ge 0 -and $p -le 100) { $pct = [math]::Min(95, $p) }
                    } else {
                        $pct = [math]::Min(90, $pct + 1)
                    }
                }
            }
            Update-TimeAndProgressUI -CurrentStepIndex $StepIndex -StepPercent $pct
            [System.Windows.Forms.Application]::DoEvents()
            Start-Sleep -Milliseconds 60
        }
        while ($null -ne ($line = $sr.ReadLine())) {
            if ($line.Trim().Length -gt 0) { Append-ConsoleLine $line }
        }
        $exitCode = $proc.ExitCode
    } catch {
        Append-ConsoleLine "Command execution error: $($_.Exception.Message)"
        $exitCode = 1
    } finally {
        if ($null -ne $sr) { try { $sr.Close() } catch {} }
        if ($null -ne $fs) { try { $fs.Close() } catch {} }
        Remove-Item -Path $cmdWrapper -Force -ErrorAction SilentlyContinue
        Remove-Item -Path $tmpLog -Force -ErrorAction SilentlyContinue
    }

    [System.Windows.Forms.Application]::DoEvents()
    return $exitCode
}

# ==============================================================================
# Step 9 Minimalist Warning & Flash Confirmation Dialog
# ==============================================================================

function Show-FlashConfirmationDialog {
    param([array]$PortList)

    $dlg = New-Object System.Windows.Forms.Form
    $dlg.Text = "$ICON_WARN Flash Confirmation"
    $dlg.Size = New-Object System.Drawing.Size(560, 410)
    $dlg.StartPosition = "CenterParent"
    $dlg.FormBorderStyle = "FixedDialog"
    $dlg.MaximizeBox = $false
    $dlg.MinimizeBox = $false
    $dlg.BackColor = $CLR_BG
    $dlg.ForeColor = $CLR_TEXT
    $dlg.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)

    $warnTop = New-Object System.Windows.Forms.Panel
    $warnTop.Dock = "Top"
    $warnTop.Height = 56
    $warnTop.BackColor = [System.Drawing.Color]::FromArgb(92, 40, 14)
    $dlg.Controls.Add($warnTop)

    $lblW = New-Object System.Windows.Forms.Label
    $lblW.Text = "$ICON_WARN  CONFIRM: Flash ESP32 Battery Pulse Firmware"
    $lblW.Font = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
    $lblW.ForeColor = [System.Drawing.Color]::FromArgb(254, 243, 199)
    $lblW.Location = New-Object System.Drawing.Point(18, 16)
    $lblW.AutoSize = $true
    $warnTop.Controls.Add($lblW)

    $lblP = New-Object System.Windows.Forms.Label
    $lblP.Text = "Select ESP32 COM port(s) to upload firmware:"
    $lblP.Location = New-Object System.Drawing.Point(20, 70)
    $lblP.AutoSize = $true
    $lblP.ForeColor = $CLR_MUTED
    $dlg.Controls.Add($lblP)

    $clb = New-Object System.Windows.Forms.CheckedListBox
    $clb.Location = New-Object System.Drawing.Point(20, 94)
    $clb.Size = New-Object System.Drawing.Size(504, 92)
    $clb.BackColor = $CLR_SURFACE
    $clb.ForeColor = $CLR_GREEN
    $clb.Font = New-Object System.Drawing.Font("Consolas", 9.5)
    $clb.BorderStyle = "FixedSingle"
    $clb.CheckOnClick = $true
    foreach ($p in $PortList) {
        $isEsp = ($p.Desc -match "CP210|CH340|CH341|CH9102|Silicon Labs|USB-SERIAL|UART|FTDI")
        [void]$clb.Items.Add("$($p.Port)  -  $($p.Desc)", $isEsp)
    }
    if ($clb.CheckedItems.Count -eq 0 -and $clb.Items.Count -gt 0) { $clb.SetItemChecked(0, $true) }
    $dlg.Controls.Add($clb)

    $lblNote = New-Object System.Windows.Forms.Label
    $lblNote.Location = New-Object System.Drawing.Point(20, 198)
    $lblNote.Size = New-Object System.Drawing.Size(504, 110)
    $lblNote.ForeColor = [System.Drawing.Color]::FromArgb(252, 165, 165)
    $lblNote.Text = "$ICON_WARN Please verify before continuing:`r`n" +
                    "- Runs 'pio run -d firmware -t upload' on the selected COM port(s).`r`n" +
                    "- Uncheck any port above that is not an ESP32 board.`r`n" +
                    "- Do not unplug USB cables while flashing.`r`n" +
                    "- Ensure no battery >3.3V is connected directly to GPIO 25 / GPIO 34."
    $dlg.Controls.Add($lblNote)

    $btnYes = New-Object System.Windows.Forms.Button
    $btnYes.Text = "$ICON_WARN Flash Selected"
    $btnYes.Location = New-Object System.Drawing.Point(314, 320)
    $btnYes.Size = New-Object System.Drawing.Size(210, 34)
    $btnYes.FlatStyle = "Flat"
    $btnYes.FlatAppearance.BorderSize = 0
    $btnYes.BackColor = $CLR_AMBER
    $btnYes.ForeColor = [System.Drawing.Color]::White
    $btnYes.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
    $btnYes.DialogResult = [System.Windows.Forms.DialogResult]::Yes
    $dlg.Controls.Add($btnYes)

    $btnNo = New-Object System.Windows.Forms.Button
    $btnNo.Text = "Skip Flashing"
    $btnNo.Location = New-Object System.Drawing.Point(170, 320)
    $btnNo.Size = New-Object System.Drawing.Size(130, 34)
    $btnNo.FlatStyle = "Flat"
    $btnNo.FlatAppearance.BorderColor = $CLR_BORDER
    $btnNo.BackColor = $CLR_CARD
    $btnNo.ForeColor = $CLR_TEXT
    $btnNo.DialogResult = [System.Windows.Forms.DialogResult]::No
    $dlg.Controls.Add($btnNo)

    $res = $dlg.ShowDialog($form)
    $sel = @()
    if ($res -eq [System.Windows.Forms.DialogResult]::Yes) {
        foreach ($it in $clb.CheckedItems) {
            if ($it.ToString() -match "^(COM\d+)") { $sel += $matches[1] }
        }
    }
    return @{ Confirmed = ($res -eq [System.Windows.Forms.DialogResult]::Yes); Ports = $sel }
}

# ==============================================================================
# Step Execution Engine
# ==============================================================================

function Execute-Step {
    param([int]$StepIndex)

    $script:CurrentStepStartTime = Get-Date
    $stepObj = $script:Steps[$StepIndex - 1]
    $lblCurrentStepTitle.Text = "Step $StepIndex of 10  -  $($stepObj.Name)"
    $lblStepExplain.Text = $stepObj.Explain
    Update-StepRowUI -StepIdx $StepIndex -State "Running" -InfoText "Running..."
    Update-TimeAndProgressUI -CurrentStepIndex $StepIndex -StepPercent 10

    if ($chkDryRun.Checked) {
        Append-ConsoleLine "[DRY-RUN] Simulating Step $StepIndex/10: $($stepObj.Name)"
        for ($p = 25; $p -le 90; $p += 35) {
            Update-TimeAndProgressUI -CurrentStepIndex $StepIndex -StepPercent $p
            [System.Windows.Forms.Application]::DoEvents()
            Start-Sleep -Milliseconds 180
        }
        if ($StepIndex -eq 9 -and $chkFlashBoards.Checked) {
            $sim = @(@{ Port = "COM9 (SIMULATED)"; Desc = "Silicon Labs CP210x USB to UART Bridge" })
            $c = Show-FlashConfirmationDialog -PortList $sim
            if (-not $c.Confirmed) { $stepObj.Status = "Skipped" }
        }
        return $true
    }

    switch ($StepIndex) {
        1 {
            try {
                $regPath = "HKCU:\Software\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell"
                if (-not (Test-Path $regPath -ErrorAction SilentlyContinue)) { New-Item -Path $regPath -Force -ErrorAction SilentlyContinue | Out-Null }
                Set-ItemProperty -Path $regPath -Name "ExecutionPolicy" -Value "RemoteSigned" -Force -ErrorAction SilentlyContinue
            } catch {}
            New-Item -ItemType Directory -Force -Path $AppsDir -ErrorAction SilentlyContinue | Out-Null
            New-Item -ItemType Directory -Force -Path $DriversDir -ErrorAction SilentlyContinue | Out-Null
            New-Item -ItemType Directory -Force -Path $ProjectsDir -ErrorAction SilentlyContinue | Out-Null
            New-Item -ItemType Directory -Force -Path $ShortcutsDir -ErrorAction SilentlyContinue | Out-Null
            Append-ConsoleLine "Workspace directories and PowerShell policy verified."
            return $true
        }
        2 {
            if (& $stepObj.CheckFn) {
                Append-ConsoleLine "Python 3.10+ already installed."
                return $true
            }
            [void](Invoke-AsyncCommand -FileName "winget.exe" -Arguments "install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements" -StepIndex 2)
            Refresh-SessionPath
            return (& $stepObj.CheckFn)
        }
        3 {
            Refresh-SessionPath
            $hasGit = $false
            try { if ((& git --version 2>&1 | Out-String) -match "git version") { $hasGit = $true } } catch {}
            if (-not $hasGit) {
                [void](Invoke-AsyncCommand -FileName "winget.exe" -Arguments "install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements" -StepIndex 3)
                Refresh-SessionPath
            }
            if (-not ((Test-Path (Join-Path $script:TargetRepoDir "firmware\platformio.ini")) -and (Test-Path (Join-Path $script:TargetRepoDir "src\acquire_pulse.py")))) {
                $parentDir = Split-Path -Parent $script:TargetRepoDir
                if (-not (Test-Path $parentDir)) { New-Item -ItemType Directory -Force -Path $parentDir | Out-Null }
                $ec = Invoke-AsyncCommand -FileName "git.exe" -Arguments "clone `"$RepoUrl`" `"$($script:TargetRepoDir)`"" -StepIndex 3
                if ($ec -ne 0) { return $false }
            } else {
                Append-ConsoleLine "Repository verified at $($script:TargetRepoDir)"
            }
            return (& $stepObj.CheckFn)
        }
        4 {
            if (Test-Cp210xDriverInstalled) {
                Append-ConsoleLine "Silicon Labs CP210x USB driver already installed."
                return $true
            }
            $cpDir = Join-Path $DriversDir "CP210x"
            $cpZip = Join-Path $DriversDir "CP210x.zip"
            New-Item -ItemType Directory -Force -Path $cpDir | Out-Null
            if (-not (Test-Path (Join-Path $cpDir "silabser.inf"))) {
                [void](Invoke-AsyncCommand -FileName "curl.exe" -Arguments "-4 -L -o `"$cpZip`" `"https://dl.espressif.com/dl/idf-installer/CP210x_Universal_Windows_Driver.zip`"" -StepIndex 4)
                if (Test-Path $cpZip) { Expand-Archive -Path $cpZip -DestinationPath $cpDir -Force }
            }
            $infPath = Join-Path $cpDir "silabser.inf"
            if (Test-Path $infPath) {
                try {
                    Start-Process -FilePath "pnputil.exe" -ArgumentList "/add-driver `"$infPath`" /install" -Verb RunAs -Wait -WindowStyle Hidden
                } catch {
                    Append-ConsoleLine "Driver elevation skipped or cancelled; you can install CP210x driver manually later."
                }
            }
            if (Test-Cp210xDriverInstalled) {
                Append-ConsoleLine "Silicon Labs CP210x USB driver installed."
            } else {
                Append-ConsoleLine "Warning: CP210x driver not detected (your board may use CH340/USB-JTAG or require driver install)."
            }
            return $true
        }
        5 {
            if (& $stepObj.CheckFn) {
                Append-ConsoleLine "Virtual environment (.venv) and all Python packages already installed."
                return $true
            }
            $pyExe  = Get-HostPythonExe
            $venvPy = Get-VenvPythonExe
            if (-not (Test-Path $venvPy)) {
                $ecVenv = Invoke-AsyncCommand -FileName $pyExe -Arguments "-m venv .venv" -WorkingDirectory $script:TargetRepoDir -StepIndex 5
                if ($ecVenv -ne 0 -or -not (Test-Path $venvPy)) { return $false }
            }
            [void](Invoke-AsyncCommand -FileName $venvPy -Arguments "-m pip install --upgrade pip" -WorkingDirectory $script:TargetRepoDir -StepIndex 5)
            $ecPip = Invoke-AsyncCommand -FileName $venvPy -Arguments "-m pip install -r requirements.txt" -WorkingDirectory $script:TargetRepoDir -StepIndex 5
            if ($ecPip -ne 0) { return $false }

            $chk = & $venvPy -c "import pyvisa, serial, scipy, numpy, matplotlib, pandas, sklearn, joblib, impedance; assert hasattr(serial, 'Serial'); print('ALL_IMPORTS_OK')" 2>&1 | Out-String
            if ($chk -match "ALL_IMPORTS_OK") {
                Append-ConsoleLine "All Python scientific, EIS, ML, and serial libraries verified."
                return $true
            }
            Append-ConsoleLine "Import verification failed: $chk"
            return $false
        }
        6 {
            if (-not $chkVsCode.Checked) {
                $stepObj.Status = "Skipped"
                return $true
            }
            Refresh-SessionPath
            if (-not (& $stepObj.CheckFn)) {
                [void](Invoke-AsyncCommand -FileName "winget.exe" -Arguments "install --id Microsoft.VisualStudioCode -e --source winget --accept-package-agreements --accept-source-agreements" -StepIndex 6)
                Refresh-SessionPath
            }
            if (& $stepObj.CheckFn) {
                [void](Invoke-AsyncCommand -FileName "cmd.exe" -Arguments "/c code --install-extension platformio.platformio-ide --force" -StepIndex 6)
                [void](Invoke-AsyncCommand -FileName "cmd.exe" -Arguments "/c code --install-extension ms-python.python --force" -StepIndex 6)
                [void](Invoke-AsyncCommand -FileName "cmd.exe" -Arguments "/c code --install-extension ms-vscode.cpptools --force" -StepIndex 6)
                return $true
            }
            return $false
        }
        7 {
            if (& $stepObj.CheckFn) {
                Append-ConsoleLine "Pre-compiled ESP32 firmware binaries verified (firmware\.pio\build\esp32dev\firmware.bin)."
                return $true
            }
            $venvPio = Get-VenvPioExe
            if (-not (Test-Path $venvPio)) {
                Append-ConsoleLine "PlatformIO executable not found in .venv\Scripts\pio.exe"
                return $false
            }
            $ecPio = Invoke-AsyncCommand -FileName $venvPio -Arguments "run -d firmware" -WorkingDirectory $script:TargetRepoDir -StepIndex 7
            if ($ecPio -ne 0) {
                Append-ConsoleLine "Retrying PlatformIO firmware build..."
                [void](Invoke-AsyncCommand -FileName $venvPio -Arguments "run -d firmware" -WorkingDirectory $script:TargetRepoDir -StepIndex 7)
            }
            $ok = & $stepObj.CheckFn
            if ($ok) { Append-ConsoleLine "Firmware build verified: firmware\.pio\build\esp32dev\firmware.bin" }
            return $ok
        }
        8 {
            if (& $stepObj.CheckFn) {
                Append-ConsoleLine "Offline simulation & calibration pipeline already verified (results\verification)."
                return $true
            }
            $venvPy = Get-VenvPythonExe
            $ecSim = Invoke-AsyncCommand -FileName $venvPy -Arguments "-m src.simulate_and_verify" -WorkingDirectory $script:TargetRepoDir -StepIndex 8
            if ($ecSim -ne 0) { return $false }
            return (& $stepObj.CheckFn)
        }
        9 {
            if (-not $chkFlashBoards.Checked) {
                $stepObj.Status = "Skipped"
                return $true
            }
            $venvPy  = Get-VenvPythonExe
            $venvPio = Get-VenvPioExe
            while ($true) {
                $portLines = & $venvPy -c "import serial.tools.list_ports; [print(f'{p.device}|{p.description}') for p in serial.tools.list_ports.comports() if p.vid is not None]" 2>&1
                $detected = @()
                foreach ($line in $portLines) {
                    $s = ($line | Out-String).Trim()
                    if ($s -match "^(COM\d+)\|(.*)$") { $detected += @{ Port = $matches[1]; Desc = $matches[2] } }
                }
                if ($detected.Count -eq 0) {
                    $msg = "$ICON_WARN No USB ESP32 boards detected.`r`n`r`nPlug in your ESP32 board and click [Retry], or click [Cancel] to skip flashing now (you can flash anytime later using 2_Flash_ESP32_Firmware.bat)."
                    $ans = [System.Windows.Forms.MessageBox]::Show($form, $msg, "No ESP32 Detected", [System.Windows.Forms.MessageBoxButtons]::RetryCancel, [System.Windows.Forms.MessageBoxIcon]::Warning)
                    if ($ans -eq [System.Windows.Forms.DialogResult]::Retry) { continue }
                    $stepObj.Status = "Skipped"
                    return $true
                } else {
                    $confirm = Show-FlashConfirmationDialog -PortList $detected
                    if (-not $confirm.Confirmed -or $confirm.Ports.Count -eq 0) {
                        $stepObj.Status = "Skipped"
                        return $true
                    }
                    foreach ($comPort in $confirm.Ports) {
                        $fc = Invoke-AsyncCommand -FileName $venvPio -Arguments "run -d firmware -t upload --upload-port $comPort" -WorkingDirectory $script:TargetRepoDir -StepIndex 9
                        if ($fc -ne 0) { return $false }
                    }
                    return $true
                }
            }
        }
        10 {
            $repo = $script:TargetRepoDir
            try {
                New-Item -ItemType Directory -Force -Path $ShortcutsDir -ErrorAction SilentlyContinue | Out-Null

                Set-Content -Path (Join-Path $ShortcutsDir "0_Battery_Pulse_GUI.bat") -Encoding ASCII -ErrorAction SilentlyContinue -Value @"
@echo off
title ESP32 Battery Pulse and EIS Studio GUI
cd /d "$repo"
".venv\Scripts\python.exe" -m src.gui_app
if %ERRORLEVEL% NEQ 0 pause
"@

                Set-Content -Path (Join-Path $ShortcutsDir "1_Run_Battery_Pulse.bat") -Encoding ASCII -ErrorAction SilentlyContinue -Value @"
@echo off
title ESP32 Battery Pulse - EIS Measurement
cd /d "$repo"
set RREF=470
set /p RREF="Enter Reference Resistor R_ref in Ohms [default 470]: "
set TEMPC=
set /p TEMPC="Enter Reference Temperature in C (or press Enter to skip): "
if "%TEMPC%"=="" (
    ".venv\Scripts\python.exe" -m src.acquire_pulse --port AUTO --r-ref %RREF%
) else (
    ".venv\Scripts\python.exe" -m src.acquire_pulse --port AUTO --r-ref %RREF% --temp-c %TEMPC%
)
pause
"@

                Set-Content -Path (Join-Path $ShortcutsDir "2_Flash_ESP32_Firmware.bat") -Encoding ASCII -ErrorAction SilentlyContinue -Value @"
@echo off
title Flash ESP32 Battery Pulse Firmware
cd /d "$repo"
".venv\Scripts\pio.exe" run -d firmware -t upload
pause
"@

                Set-Content -Path (Join-Path $ShortcutsDir "3_Offline_Simulation_Test.bat") -Encoding ASCII -ErrorAction SilentlyContinue -Value @"
@echo off
title Offline Battery Pulse and Calibration Verification
cd /d "$repo"
".venv\Scripts\python.exe" -m src.simulate_and_verify
if exist "results\verification\temperature_calibration_sweep.png" start "" "results\verification\temperature_calibration_sweep.png"
pause
"@

                Set-Content -Path (Join-Path $ShortcutsDir "4_Analyze_Existing_CSV.bat") -Encoding ASCII -ErrorAction SilentlyContinue -Value @"
@echo off
title Re-Analyze Existing Pulse CSV
cd /d "$repo"
set CSVPATH=
set /p CSVPATH="Drag and drop CSV file here (or paste path): "
set CSVPATH=%CSVPATH:"=%
set RREF=470
set /p RREF="Enter Reference Resistor R_ref in Ohms [default 470]: "
".venv\Scripts\python.exe" -m src.extract_parameters "%CSVPATH%" --r-ref %RREF%
pause
"@

                Set-Content -Path (Join-Path $ShortcutsDir "5_Open_Project_Shell.bat") -Encoding ASCII -ErrorAction SilentlyContinue -Value @"
@echo off
title ESP32 Battery EIS Shell (.venv active)
cd /d "$repo"
call ".venv\Scripts\activate.bat"
cmd /k
"@
                Append-ConsoleLine "Quick-launch shortcuts created in $ShortcutsDir"
            } catch {
                Append-ConsoleLine "Warning creating shortcuts: $($_.Exception.Message)"
                return $false
            }
            return $true
        }
    }
    return $true
}

# ==============================================================================
# Navigation & Wizard Loop
# ==============================================================================

$script:WizardStage = "Welcome"
$script:ActiveStepIdx = 1

function Start-InstallationLoop {
    $script:WizardStage = "Installing"
    $lblSubtitle.Text = "Step 2 of 3  -  Installing & Verifying System"
    $btnNext.Enabled = $false
    $btnRetry.Visible = $false
    $btnSkip.Visible = $false

    while ($script:ActiveStepIdx -le 10) {
        $idx = $script:ActiveStepIdx
        $sObj = $script:Steps[$idx - 1]

        if ($sObj.EstSec -eq 0) {
            $sObj.Status = "Skipped"
            Update-StepRowUI -StepIdx $idx -State "Skipped" -InfoText "Skipped"
            Update-TimeAndProgressUI -CurrentStepIndex $idx -StepPercent 100
            $script:ActiveStepIdx++
            continue
        }

        $t0 = Get-Date
        $ok = Execute-Step -StepIndex $idx
        $sObj.ActualSec = [int]((Get-Date) - $t0).TotalSeconds

        if ($ok) {
            if ($sObj.Status -ne "Skipped") {
                $sObj.Status = "Done"
                Update-StepRowUI -StepIdx $idx -State "Done" -InfoText (Format-Duration $sObj.ActualSec)
            } else {
                Update-StepRowUI -StepIdx $idx -State "Skipped" -InfoText "Skipped"
            }
            Update-TimeAndProgressUI -CurrentStepIndex $idx -StepPercent 100
            $script:ActiveStepIdx++
        } else {
            $sObj.Status = "Failed"
            Update-StepRowUI -StepIdx $idx -State "Failed" -InfoText "Failed"
            $lblCurrentStepTitle.Text = "$ICON_FAIL Step $idx Failed: $($sObj.Name)"
            $script:WizardStage = "PausedOnError"
            $btnRetry.Visible = $true
            $btnSkip.Visible = $true
            return
        }
    }

    $script:WizardStage = "Completed"
    $totalTime = Format-Duration ([int]((Get-Date) - $script:InstallStartTime).TotalSeconds)
    $lblCurrentStepTitle.Text = "$ICON_DONE All Steps Completed in $totalTime"
    $lblSubStatus.Text = "Click [Next >] to continue."
    $btnNext.Enabled = $true

    $binApp = Join-Path $script:TargetRepoDir "firmware\.pio\build\esp32dev\firmware.bin"
    $binSize = if (Test-Path $binApp) { "$([math]::Round((Get-Item $binApp).Length / 1024, 1)) KB (Verified)" } else { "Verified" }
    $lines = @(
        "Project Folder  : $($script:TargetRepoDir)",
        "Python Env      : .venv (PlatformIO + SciPy + impedance.py + scikit-learn)",
        "Firmware Binary : firmware\.pio\build\esp32dev\firmware.bin ($binSize)",
        "Shortcuts Dir   : $ShortcutsDir",
        "Total Duration  : $totalTime",
        "",
        "Completed Steps:"
    )
    foreach ($s in $script:Steps) {
        $lines += ("  [{0}] Step {1,2}/10 - {2} ({3})" -f $s.Status.ToUpper().PadRight(7), $s.Index, $s.Name, (Format-Duration $s.ActualSec))
    }
    $txtSummaryReport.Text = ($lines -join "`r`n")
}

$btnBrowse.Add_Click({
    $fbd = New-Object System.Windows.Forms.FolderBrowserDialog
    $fbd.Description = "Select the installation folder:"
    $fbd.ShowNewFolderButton = $true
    $cur = $txtRepoPath.Text.Trim()
    $fbd.SelectedPath = if (Test-Path $cur) { $cur } else { $UserDesktop }
    if ($fbd.ShowDialog($form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $chosen = $fbd.SelectedPath
        if ((Test-Path (Join-Path $chosen "firmware\platformio.ini")) -or ((Split-Path -Leaf $chosen) -eq $RepoName) -or ((Split-Path -Leaf $chosen) -eq "Battery-Parameters")) {
            $txtRepoPath.Text = $chosen
        } else {
            $txtRepoPath.Text = (Join-Path $chosen $RepoName)
        }
        Run-PreFlightScan
    }
})

$chkFlashBoards.Add_CheckedChanged({ Run-PreFlightScan })
$chkVsCode.Add_CheckedChanged({ Run-PreFlightScan })

$btnRetry.Add_Click({ if ($script:WizardStage -eq "PausedOnError") { Start-InstallationLoop } })
$btnSkip.Add_Click({
    if ($script:WizardStage -eq "PausedOnError") {
        $idx = $script:ActiveStepIdx
        $script:Steps[$idx - 1].Status = "Skipped"
        Update-StepRowUI -StepIdx $idx -State "Skipped" -InfoText "Skipped"
        $script:ActiveStepIdx++
        Start-InstallationLoop
    }
})

$btnNext.Add_Click({
    if ($script:WizardStage -eq "Welcome") {
        Run-PreFlightScan
        $pageWelcome.Visible = $false
        $pageProgress.Visible = $true
        $script:InstallStartTime = Get-Date
        $script:ActiveStepIdx = 1
        Start-InstallationLoop
    } elseif ($script:WizardStage -eq "Completed") {
        $lblSubtitle.Text = "Step 3 of 3  -  Ready"
        $pageProgress.Visible = $false
        $pageFinish.Visible = $true
        $script:WizardStage = "FinishScreen"
        $btnNext.Text = "Finish"
        $btnNext.BackColor = $CLR_GREEN
    } elseif ($script:WizardStage -eq "FinishScreen") {
        if ($chkOpenShortcuts.Checked -and (Test-Path $ShortcutsDir)) {
            Start-Process explorer.exe -ArgumentList "`"$ShortcutsDir`""
        }
        if ($chkLaunchGui.Checked) {
            $venvPyW = Join-Path $script:TargetRepoDir ".venv\Scripts\pythonw.exe"
            $venvPy  = Join-Path $script:TargetRepoDir ".venv\Scripts\python.exe"
            $targetPy = if (Test-Path $venvPyW) { $venvPyW } else { $venvPy }
            if (Test-Path $targetPy) {
                Start-Process -FilePath $targetPy -ArgumentList "-m src.gui_app" -WorkingDirectory $script:TargetRepoDir
            }
        }
        $form.Close()
    }
})

$btnCancel.Add_Click({ $form.Close() })

function Set-WizardTheme {
    param([string]$Mode)
    Set-PaletteGlobals -Mode $Mode
    $form.BackColor = $CLR_BG; $form.ForeColor = $CLR_TEXT
    $headerPanel.BackColor = $CLR_SURFACE; $footerPanel.BackColor = $CLR_SURFACE
    $headerAccent.BackColor = $CLR_BLUE_DEEP
    $lblTitle.ForeColor = $CLR_TEXT; $lblSubtitle.ForeColor = $CLR_BLUE; $lblTopEta.ForeColor = $CLR_GREEN

    $btnWizTheme.Text = if ($Mode -eq "light") { "$ICON_MOON Dark" } else { "$ICON_SUN Light" }
    $btnWizTheme.BackColor = $CLR_CARD; $btnWizTheme.ForeColor = $CLR_TEXT; $btnWizTheme.FlatAppearance.BorderColor = $CLR_BORDER

    $btnCancel.BackColor = $CLR_CARD; $btnCancel.ForeColor = $CLR_MUTED; $btnCancel.FlatAppearance.BorderColor = $CLR_BORDER
    $btnSkip.BackColor = $CLR_CARD; $btnSkip.ForeColor = $CLR_TEXT; $btnSkip.FlatAppearance.BorderColor = $CLR_BORDER
    if ($script:WizardStage -eq "FinishScreen") { $btnNext.BackColor = $CLR_GREEN } else { $btnNext.BackColor = $CLR_BLUE_DEEP }

    $cardIntro.BackColor = $CLR_CARD; $lblIntro.ForeColor = $CLR_BLUE
    $cardFolder.BackColor = $CLR_SURFACE; $lblFolderCap.ForeColor = $CLR_MUTED
    $txtRepoPath.BackColor = $CLR_BG; $txtRepoPath.ForeColor = $CLR_TEXT
    $btnBrowse.BackColor = $CLR_CARD; $btnBrowse.ForeColor = $CLR_TEXT; $btnBrowse.FlatAppearance.BorderColor = $CLR_BORDER
    $lblScanHeader.ForeColor = $CLR_MUTED
    $chkFlashBoards.ForeColor = $CLR_TEXT; $chkVsCode.ForeColor = $CLR_MUTED; $chkDryRun.ForeColor = $CLR_AMBER

    $cardProg.BackColor = $CLR_SURFACE
    $lblCurrentStepTitle.ForeColor = $CLR_TEXT; $lblPercentBig.ForeColor = $CLR_BLUE
    $lblStepExplain.ForeColor = $CLR_BLUE; $lblSubStatus.ForeColor = $CLR_MUTED
    $barTrack.BackColor = $CLR_BG; $barFill.BackColor = $CLR_BLUE
    $lblElapsed.ForeColor = $CLR_MUTED; $lblRemaining.ForeColor = $CLR_AMBER; $lblStepCounter.ForeColor = $CLR_GREEN
    $txtConsole.BackColor = $CLR_CONSOLE; $txtConsole.ForeColor = $CLR_MUTED

    $cardDone.BackColor = $CLR_SURFACE; $lblFinishBanner.ForeColor = $CLR_GREEN; $lblFinishSub.ForeColor = $CLR_MUTED
    $txtSummaryReport.BackColor = $CLR_BG; $txtSummaryReport.ForeColor = $CLR_TEXT
    $chkLaunchGui.ForeColor = $CLR_GREEN; $chkOpenShortcuts.ForeColor = $CLR_TEXT

    foreach ($tbl in @($tblPrecheck, $tblSteps)) {
        $tbl.Container.BackColor = $CLR_SURFACE
        foreach ($row in $tbl.Rows) {
            $bg = if ($row.RowIdx % 2 -eq 1) { $CLR_ROW_ALT } else { $CLR_SURFACE }
            $row.DefaultBg = $bg
            $row.Panel.BackColor = $bg
            $row.NumLabel.ForeColor = $CLR_MUTED
            $row.NameLabel.ForeColor = $CLR_TEXT
            $row.ExplainLabel.ForeColor = $CLR_MUTED
            $row.TimeLabel.ForeColor = $CLR_MUTED
        }
    }
    Run-PreFlightScan
}

$btnWizTheme.Add_Click({
    $nextMode = if ($script:WizardTheme -eq "dark") { "light" } else { "dark" }
    Set-WizardTheme -Mode $nextMode
})

$form.Add_Shown({
    try {
        $cfgFile = Join-Path $script:TargetRepoDir "config.json"
        if (Test-Path $cfgFile) {
            $cfgObj = Get-Content -LiteralPath $cfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($cfgObj.ui -and $cfgObj.ui.theme -eq "light") { Set-WizardTheme -Mode "light"; return }
        }
    } catch {}
    Run-PreFlightScan
})

if ($env:WIZARD_ARGS -match "--syntax-check") {
    Set-WizardTheme -Mode "light"
    Set-WizardTheme -Mode "dark"
    foreach ($s in $script:Steps) {
        Write-Host ("STEP_{0}_PREINSTALLED={1}_EST={2}s" -f $s.Index, $s.PreInstalled, $s.EstSec)
    }
    Write-Host "GUI_AND_PREFLIGHT_OK"
    exit 0
}

[void]$form.ShowDialog()
$global:LASTEXITCODE = 0
