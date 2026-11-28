# The Windows shortcut's start (shortcut.py, install.ps1): the launcher with no window, its output in a log; when it
# fails, a message with the log's last lines and a button to try again, as the Mac app shows it.
#
# Run as `iex (Get-Content -Raw …)`, not -File: a script file would need the execution policy's leave. Windows
# PowerShell 5.1.

& {
  $launcher = Join-Path $HOME '.local\bin\volleyball-stats.cmd'
  $folder = Join-Path $env:LOCALAPPDATA 'Volleyball Stats'
  $log = Join-Path $folder 'start.log'
  New-Item -ItemType Directory -Force $folder | Out-Null
  $fr = (Get-UICulture).TwoLetterISOLanguageName -eq 'fr'
  while ($true) {
    # cmd strips the outer quotes of /c's line; its exit code is the launcher's.
    $run = Start-Process cmd.exe -ArgumentList "/d /c `"`"$launcher`" > `"$log`" 2>&1`"" -NoNewWindow -Wait -PassThru
    if (-not $run.ExitCode) { return }
    Add-Type -AssemblyName System.Windows.Forms
    $said = (Get-Content -Encoding UTF8 -LiteralPath $log -Tail 12 -ErrorAction SilentlyContinue) -join "`n"
    $text = $(if ($fr) { "Volleyball Stats s'est arrêté sur une erreur." } else { 'Volleyball Stats stopped on an error.' }) + "`n`n$said"
    if ([Windows.Forms.MessageBox]::Show($text, 'Volleyball Stats', 'RetryCancel', 'Error') -ne 'Retry') { return }
  }
}
