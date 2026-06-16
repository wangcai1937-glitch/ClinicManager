$WS = New-Object -ComObject WScript.Shell
$SC = $WS.CreateShortcut("C:\Users\nd\Desktop\诊所管理系统.lnk")
$SC.TargetPath = "F:\Python\Python313\python.exe"
$SC.Arguments = "main.py"
$SC.WorkingDirectory = "F:\ClinicManager"
$SC.WindowStyle = 1
$SC.Description = "诊所管理系统 - 个体医生诊所管理"
$SC.Save()
Write-Output "Shortcut created"
