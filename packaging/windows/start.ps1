# The Windows shortcut's start, once checked on a PC (docs/easier.md, step 8): the launcher with no window, its output
# in a log; when it fails, a message with the log's last lines and a button to try again, as the Mac app shows it.
#
# Run as `iex (Get-Content -Raw …)`, not -File: a script file would need the execution policy's leave. Windows
# PowerShell 5.1.

& {
  $launcher = Join-Path $HOME '.local\bin\volleyball-stats.cmd'
  $folder = Join-Path $env:LOCALAPPDATA 'Volleyball Stats'
  $log = Join-Path $folder 'start.log'
  New-Item -ItemType Directory -Force $folder | Out-Null
  # A start while the app runs (its window opened again): the running one's launcher still writes its log.
  Remove-Item (Join-Path $folder 'start-*.log') -ErrorAction SilentlyContinue
  try { [IO.File]::Open($log, 'OpenOrCreate', 'Write', 'None').Close() } catch { $log = Join-Path $folder "start-$PID.log" }
  $fr = (Get-UICulture).TwoLetterISOLanguageName -eq 'fr'
  while ($true) {
    # cmd strips the outer quotes of /c's line; its exit code is the launcher's. Not Start-Process -Wait: its job object
    # lets no process out, so the app's jobs would end with it and its restart (procs.start_apart) at once.
    $info = New-Object Diagnostics.ProcessStartInfo 'cmd.exe', "/d /c `"`"$launcher`" > `"$log`" 2>&1`""
    $info.UseShellExecute = $false
    $run = [Diagnostics.Process]::Start($info)
    $run.WaitForExit()
    if (-not $run.ExitCode) {
      if ($log -like '*\start-*.log') { Remove-Item -LiteralPath $log -ErrorAction SilentlyContinue }
      return
    }
    Add-Type -AssemblyName System.Windows.Forms
    $said = (Get-Content -Encoding UTF8 -LiteralPath $log -Tail 12 -ErrorAction SilentlyContinue) -join "`n"
    $text = $(if ($fr) { "Volleyball Stats s'est arrêté sur une erreur." } else { 'Volleyball Stats stopped on an error.' }) + "`n`n$said"
    if ([Windows.Forms.MessageBox]::Show($text, 'Volleyball Stats', 'RetryCancel', 'Error') -ne 'Retry') { return }
  }
}
