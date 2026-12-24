# Installs volleyball-stats on Windows, then starts it; run again, it brings the code up to date (a broken install
# repaired), then starts it, unless an analysis or an import runs.
#
#   irm https://raw.githubusercontent.com/josselinbuils/volleyball-stats/main/install.ps1 | iex
#
# No admin rights, no git: uv (its own installer), the code from GitHub's archive (updates.py), the libraries, ffmpeg
# and the models (Diagnostics' download), the launcher, then the app, which puts its shortcut on the desktop and in the
# Start menu. setup.exe (packaging/windows) runs it. VOLLEYBALL_STATS_DIR: the folder (else the one of the install its
# launcher names, else ~\volleyball-stats);
# VOLLEYBALL_STATS_FROM: the one of an install it takes the place of, removed once this one is whole;
# VOLLEYBALL_STATS_MATCHES: the matches' own folder, `outputs` and `data` there its junctions (an install's matches are
# moved to it: relocate.py); VOLLEYBALL_STATS_UNINSTALL=1 removes the app and uv's cache (uv too, when it brought it),
# =matches the matches too; VOLLEYBALL_STATS_PAUSE=1 waits for Enter on a failure (setup.exe's window would close on
# it). A failure sets $VolleyballStatsFailed (`exit` would close the window of a PowerShell it was pasted in).
#
# Windows PowerShell 5.1 runs it: no `??`, no `&&`, native commands' failures checked by their exit code. Run in its own
# scope: `iex` would leave its settings in the caller's session.

$global:VolleyballStatsFailed = $false
& {
  $ErrorActionPreference = 'Stop'
  # Invoke-WebRequest's own bar makes it many times slower.
  $ProgressPreference = 'SilentlyContinue'
  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
  $raw = 'https://raw.githubusercontent.com/josselinbuils/volleyball-stats/main'
  $fr = (Get-UICulture).TwoLetterISOLanguageName -eq 'fr'
  $name = 'Volleyball Stats'
  $working = if ($fr) { "$name travaille encore (analyse ou import) : attendez sa fin, ou arrêtez-le dans l'application" } else { "$name is still working (an analysis or an import): wait for its end, or stop it in the app" }

  function Say($inFrench, $inEnglish) {
    Write-Host ''
    Write-Host $(if ($fr) { $inFrench } else { $inEnglish }) -ForegroundColor Cyan
  }

  # A junction removed, never what it points to: Remove-Item -Recurse on one empties its folder in PowerShell 5.1.
  # The folder it pointed to, else none.
  function Unlink($path) {
    $link = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    if (-not ($link -and $link.LinkType)) { return $null }
    $target = @($link.Target)[0]
    [IO.Directory]::Delete($link.FullName)
    return $target
  }

  function Check($what) {
    if ($LASTEXITCODE) { throw "$what (exit $LASTEXITCODE)" }
  }

  function Remove($path) {
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction Continue }
  }

  # A launcher's path, under the user's folder through %USERPROFILE%: cmd reads a .cmd in the console's code page.
  function InCmd($path) {
    if ($path.StartsWith($HOME, [StringComparison]::OrdinalIgnoreCase)) { return '%USERPROFILE%' + $path.Substring($HOME.Length) }
    return $path
  }

  # The folder of the install the launcher names, none without one or once its disk is gone.
  function Named {
    if (-not (Test-Path -LiteralPath $launcher)) { return $null }
    $line = Get-Content -Encoding UTF8 -LiteralPath $launcher | Where-Object { $_ -like 'cd /d "?*"' } | Select-Object -First 1
    if (-not $line) { return $null }
    $folder = $line.Substring(7, $line.Length - 8)
    if ($folder.StartsWith('%USERPROFILE%', [StringComparison]::OrdinalIgnoreCase)) { $folder = $HOME + $folder.Substring(13) }
    # Not Split-Path, which throws on a drive that is gone.
    $parent = [IO.Path]::GetDirectoryName($folder)
    if (Test-Path -LiteralPath $(if ($parent) { $parent } else { $folder })) { return $folder }
    return $null
  }

  # Whether an analysis or an import runs (`jobs`), as the install itself tells: one too broken to tell is repaired.
  function Working($dir) {
    $python = "$dir\.venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) { return $false }
    # Under 'Stop', 5.1 throws on a native command's stderr redirected.
    $ErrorActionPreference = 'Continue'
    Push-Location -LiteralPath $dir
    try { $said = & $python -c "from pathlib import Path; from volleyball_stats import jobs; print(any(j['running'] for j in jobs.state(Path('outputs'))))" 2>$null } catch { $said = $null }
    Pop-Location
    return "$said".Trim() -eq 'True'
  }

  function StopApp($dir) {
    if ((Test-Path -LiteralPath $uv) -and (Test-Path -LiteralPath "$dir\pyproject.toml")) {
      Push-Location -LiteralPath $dir
      # 5.1 throws on a native command's stderr redirected under 'Stop'.
      try { & $uv run --no-sync stats stop 2>$null | Out-Null } catch {}
      Pop-Location
    }
  }

  # The matches stay where they are while an analysis or an import still writes there.
  function WaitForJobs($dir) {
    $under = $dir.TrimEnd('\') + '\'
    for ($n = 0; $n -lt 20; $n++) {
      $running = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($under, [StringComparison]::OrdinalIgnoreCase) }
      if (-not $running) { return }
      Start-Sleep -Milliseconds 500
    }
    throw $working
  }

  # What the installs put in their folder; the matches' folders stay.
  function RemoveCode($dir) {
    Remove "$dir\.venv"
    Remove "$dir\models"
    $installed = "$dir\.install.json"
    if (Test-Path -LiteralPath $installed) {
      foreach ($file in (Get-Content -Raw -Encoding UTF8 -LiteralPath $installed | ConvertFrom-Json).files) { Remove (Join-Path $dir $file) }
      Remove $installed
      $folders = Get-ChildItem -LiteralPath $dir -Directory | Where-Object { 'outputs', 'data' -notcontains $_.Name }
      $folders | ForEach-Object { Get-ChildItem -LiteralPath $_.FullName -Directory -Recurse -Filter __pycache__ } | ForEach-Object { Remove $_.FullName }
      $folders | ForEach-Object { $_; Get-ChildItem -LiteralPath $_.FullName -Directory -Recurse } | Sort-Object { $_.FullName.Length } -Descending |
        Where-Object { -not (Get-ChildItem -LiteralPath $_.FullName -Force) } | ForEach-Object { Remove $_.FullName }
    }
  }

  function RemoveEmpty($dir) {
    if ((Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force)) { Remove $dir }
  }

  $bin = Join-Path $HOME '.local\bin'
  $launcher = Join-Path $bin 'volleyball-stats.cmd'
  $dir = if ($env:VOLLEYBALL_STATS_DIR) { $env:VOLLEYBALL_STATS_DIR } else { Named }
  if (-not $dir) { $dir = Join-Path $HOME 'volleyball-stats' }
  # Written when this script brought uv: its uninstall removes it too, with its cache and Pythons (app.UV_OURS).
  $ours = Join-Path $HOME '.local\share\volleyball-stats\uv-installed'
  $found = Get-Command uv -ErrorAction SilentlyContinue
  $uv = if ($found) { $found.Source } else { Join-Path $bin 'uv.exe' }
  # Set here: `finally` would read a pasted-in session's own $work else.
  $here, $work = (Get-Location), $null

  try {
    # uv takes a Python of the process's kind: a 32-bit one has no torch.
    if ([Environment]::Is64BitOperatingSystem -and -not [Environment]::Is64BitProcess) {
      throw $(if ($fr) { 'ouvrez Windows PowerShell, pas sa version (x86)' } else { 'open Windows PowerShell, not its (x86) version' })
    }
    if ($env:VOLLEYBALL_STATS_UNINSTALL) {
      Say "Désinstallation de $name…" "Uninstalling $name…"
      StopApp $dir
      # Before anything walks the folder: the matches' own folder (setup.exe's page) out of its reach.
      foreach ($part in 'outputs', 'data') {
        $target = Unlink (Join-Path $dir $part)
        if ($target -and $env:VOLLEYBALL_STATS_UNINSTALL -eq 'matches') {
          Remove $target
          RemoveEmpty (Split-Path $target)
        }
      }
      $uvOurs = Test-Path -LiteralPath $ours
      foreach ($folder in 'Desktop', 'Programs', 'LocalApplicationData') {
        $at = [Environment]::GetFolderPath($folder)
        if ($at) { Remove (Join-Path $at $(if ($folder -eq 'LocalApplicationData') { $name } else { "$name.lnk" })) }
      }
      Remove $launcher
      Remove (Join-Path $HOME '.local\share\volleyball-stats')
      RemoveCode $dir
      if ($env:VOLLEYBALL_STATS_UNINSTALL -eq 'matches') {
        Remove "$dir\outputs"
        Remove "$dir\data"
      }
      # Most of the room: the libraries stay in uv's cache, the .venv only links to them. A cache: emptied even when uv
      # was there before (another project's .venv keeps its links); uv and its Pythons only when this script brought it.
      if (Test-Path -LiteralPath $uv) { & $uv cache clean }
      if ($uvOurs -and (Test-Path -LiteralPath $uv)) {
        $pythons = & $uv python dir
        if ($pythons) { Remove $pythons }
        foreach ($program in 'uv.exe', 'uvx.exe', 'uvw.exe') { Remove (Join-Path $bin $program) }
      }
      RemoveEmpty $dir
      return
    }

    $old = $env:VOLLEYBALL_STATS_FROM
    if ($old -and (($old.TrimEnd('\') -eq $dir.TrimEnd('\')) -or -not (Test-Path -LiteralPath $old))) { $old = $null }
    # Its code and libraries are not replaced under an analysis or an import.
    foreach ($app in $dir, $old) { if ($app -and (Working $app)) { throw $working } }

    if (-not (Test-Path -LiteralPath $uv)) {
      Say 'Installation de uv…' 'Installing uv…'
      powershell.exe -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
      Check 'uv'
      New-Item -ItemType Directory -Force (Split-Path $ours) | Out-Null
      Set-Content -LiteralPath $ours ''
    }

    $work = Join-Path ([IO.Path]::GetTempPath()) ('volleyball-stats-' + [guid]::NewGuid())
    New-Item -ItemType Directory $work | Out-Null

    if ($env:VOLLEYBALL_STATS_MATCHES) {
      $matchesDir = [IO.Path]::GetFullPath($env:VOLLEYBALL_STATS_MATCHES)
      # A junction needs no admin rights, but a folder on this computer.
      $drive = [IO.Path]::GetPathRoot($matchesDir)
      if ($drive.StartsWith('\\') -or ([IO.DriveInfo]$drive).DriveType -eq 'Network') {
        throw $(if ($fr) { 'choisissez pour les matchs un dossier de cet ordinateur, pas du réseau' } else { "choose a folder on this computer for the matches, not on the network" })
      }
      $app = if ($old) { $old } else { $dir }
      $elsewhere = foreach ($part in 'outputs', 'data') {
        $there = Get-Item -LiteralPath (Join-Path $app $part) -Force -ErrorAction SilentlyContinue
        $now = if ($there -and $there.LinkType) { Split-Path @($there.Target)[0] } else { $app }
        if ($there -and $now.TrimEnd('\') -ne $matchesDir.TrimEnd('\')) { $part }
      }
      if ($old -or $elsewhere) {
        StopApp $app
        WaitForJobs $app
        Say 'Déplacement…' 'Moving…'
      }
      Invoke-WebRequest "$raw/src/volleyball_stats/relocate.py" -OutFile "$work\relocate.py" -UseBasicParsing
      $env:VOLLEYBALL_STATS_LANG = if ($fr) { 'fr' } else { 'en' }
      Set-Location -LiteralPath $work
      & $uv run --no-project --python 3.12 -- python -I "$work\relocate.py" $app $matchesDir $dir
      Check $(if ($fr) { 'déplacement des matchs' } else { 'moving the matches' })
    }
    # Not downloaded again.
    if ($old -and (Test-Path -LiteralPath "$old\models") -and -not (Test-Path -LiteralPath "$dir\models")) {
      New-Item -ItemType Directory -Force $dir | Out-Null
      Copy-Item -Recurse -LiteralPath "$old\models" "$dir\models"
    }

    if (-not (Test-Path -LiteralPath "$dir\.git")) {
      # Its libraries' files in use would stop uv.
      StopApp $dir
      Say "Téléchargement de $name…" "Downloading $name…"
      Invoke-WebRequest "$raw/src/volleyball_stats/updates.py" -OutFile "$work\updates.py" -UseBasicParsing
      Set-Location -LiteralPath $work
      & $uv run --no-project --python 3.12 -- python -I "$work\updates.py" install $dir
      Check 'download'
    }

    Set-Location -LiteralPath $dir
    Say 'Installation des bibliothèques : la première fois, de longues minutes…' 'Installing the libraries: the first time, many minutes…'
    & $uv sync
    Check 'uv sync'
    Say 'Téléchargement de ffmpeg et des modèles…' 'Downloading ffmpeg and the models…'
    & $uv run python -m volleyball_stats.doctor --models
    Check 'models'

    New-Item -ItemType Directory -Force $bin | Out-Null
    # Written in UTF-8, read so from its second line on: a folder with an accent is found.
    $text = "@echo off`r`nchcp 65001 >nul`r`ncd /d `"$(InCmd $dir)`"`r`n`"$(InCmd $uv)`" run stats %*`r`n"
    [IO.File]::WriteAllText($launcher, $text, (New-Object Text.UTF8Encoding $false))

    # The launcher starts this one from now on.
    if ($old) {
      foreach ($part in 'outputs', 'data') { Unlink (Join-Path $old $part) | Out-Null }
      RemoveCode $old
      foreach ($file in 'unins000.exe', 'unins000.dat') { Remove (Join-Path $old $file) }
      RemoveEmpty $old
    }

    Say "Ouverture de $name : la prochaine fois, son raccourci sur le bureau." "Opening ${name}: next time, its shortcut on the desktop."
    # As its shortcut starts it (shortcut.windows_command): no window but the app's, a failed start said.
    $start = "$dir\packaging\windows\start.ps1".Replace("'", "''")
    Start-Process -FilePath "$env:SystemRoot\System32\conhost.exe" -ArgumentList "--headless powershell.exe -NoProfile -Command `"iex (Get-Content -Raw -Encoding UTF8 -LiteralPath '$start')`""
  } catch {
    Write-Host ''
    Write-Host $(if ($fr) { "L'installation a échoué : $_" } else { "The installation failed: $_" }) -ForegroundColor Red
    if ($env:VOLLEYBALL_STATS_PAUSE) { Read-Host $(if ($fr) { 'Entrée pour fermer' } else { 'Enter to close' }) | Out-Null }
    $global:VolleyballStatsFailed = $true
  } finally {
    Set-Location -LiteralPath $here -ErrorAction SilentlyContinue
    if ($work) { Remove $work }
  }
}
