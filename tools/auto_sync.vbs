' Runs auto_sync.ps1 with no window at all (a plain PowerShell task would flash a console every time).
Set shell = CreateObject("WScript.Shell")
here = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))
shell.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & here & "auto_sync.ps1""", 0, True
