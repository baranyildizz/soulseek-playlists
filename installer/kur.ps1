# Soulseek Playlists + slskd kurulumu (yalnızca bu Windows kullanıcısı için; yönetici izni gerekmez).
# Parola yalnızca bu bilgisayardaki slskd.yml dosyasına yazılır, başka yere gönderilmez.
param(
    [string]$Local = $env:LOCALAPPDATA,
    [string]$Desktop = [Environment]::GetFolderPath('Desktop'),
    [string]$StartMenu = [Environment]::GetFolderPath('Programs'),
    [string]$Music = [Environment]::GetFolderPath('MyMusic'),
    [int]$WebPort = 5030,
    [string]$TestAnswers            # JSON: penceresiz deneme (user, password, output, share)
)
$ErrorActionPreference = 'Stop'
$Marker = '# Soulseek Playlists kurulum aracı oluşturdu'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = Join-Path $Local 'Programs\SoulseekPlaylists'
$SlskdDir = Join-Path $Local 'Programs\slskd'
$DataDir = Join-Path $Local 'SoulseekPlaylists'
$SlskdData = Join-Path $Local 'slskd'
$Yaml = Join-Path $SlskdData 'slskd.yml'
$Config = Join-Path $DataDir 'config.json'
$Utf8 = New-Object Text.UTF8Encoding($false)
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Quote-Yaml([string]$Text) { "'" + $Text.Replace("'", "''") + "'" }

function New-WebPassword {
    $bytes = New-Object byte[] 18
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $random.GetBytes($bytes); $random.Dispose()
    [Convert]::ToBase64String($bytes).Replace('+', 'x').Replace('/', 'y')
}

function Test-OwnYaml { (Test-Path -LiteralPath $Yaml) -and ([IO.File]::ReadAllText($Yaml).StartsWith($Marker)) }

function Test-Files {
    # USB'den eksik veya bozuk kopyalanan dosyayı kurmadan önce yakala.
    $sums = [IO.File]::ReadAllText((Join-Path $Here 'SHA256.json')) | ConvertFrom-Json
    foreach ($entry in $sums.PSObject.Properties) {
        $file = Join-Path $Here $entry.Name
        if (-not (Test-Path -LiteralPath $file)) { throw "Eksik dosya: $($entry.Name). USB'deki klasörü yeniden kopyalayın." }
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $entry.Value) {
            throw "Bozuk dosya: $($entry.Name). USB'deki klasörü yeniden kopyalayın."
        }
    }
}

function Stop-Installed {
    # Yalnızca bu aracın kurduğu klasörlerden çalışan programlar kapatılır.
    foreach ($process in Get-Process -Name 'slskd', 'Soulseek Playlists' -ErrorAction SilentlyContinue) {
        $path = try { $process.Path } catch { $null }
        if ($path -and ($path.StartsWith($AppDir + '\', 'OrdinalIgnoreCase') -or $path.StartsWith($SlskdDir + '\', 'OrdinalIgnoreCase'))) {
            $process.Kill(); [void]$process.WaitForExit(10000)
        }
    }
}

function Expand-Into([string]$Zip, [string]$Target, [string]$Inner) {
    # Önce yanına açılır, sonra yer değiştirilir: yarım kalan kurulum çalışan sürümü bozmaz.
    $new = $Target + '.yeni'; $old = $Target + '.eski'
    foreach ($folder in $new, $old) { if (Test-Path -LiteralPath $folder) { Remove-Item -LiteralPath $folder -Recurse -Force } }
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $Target))
    [IO.Compression.ZipFile]::ExtractToDirectory($Zip, $new)
    $from = if ($Inner) { Join-Path $new $Inner } else { $new }
    if (Test-Path -LiteralPath $Target) { Move-Item -LiteralPath $Target -Destination $old }
    Move-Item -LiteralPath $from -Destination $Target
    foreach ($folder in $new, $old) { if (Test-Path -LiteralPath $folder) { Remove-Item -LiteralPath $folder -Recurse -Force } }
}

function Write-Settings($Answers) {
    [void][IO.Directory]::CreateDirectory($Answers.output)
    [void][IO.Directory]::CreateDirectory($DataDir)
    $downloads = Join-Path $SlskdData 'downloads'
    if (-not (Test-Path -LiteralPath $Yaml) -or (Test-OwnYaml)) {
        [void][IO.Directory]::CreateDirectory($downloads)
        [void][IO.Directory]::CreateDirectory((Join-Path $SlskdData 'incomplete'))
        $lines = @($Marker, '# Yönetim sayfası yalnızca bu bilgisayardan açılır.',
            'web:', "  port: $WebPort", '  ip_address: 127.0.0.1', '  https:', '    disabled: true',
            '  authentication:', '    username: slskd', ('    password: ' + (Quote-Yaml (New-WebPassword))),
            'directories:', ('  downloads: ' + (Quote-Yaml $downloads)),
            ('  incomplete: ' + (Quote-Yaml (Join-Path $SlskdData 'incomplete'))),
            'soulseek:', ('  username: ' + (Quote-Yaml $Answers.user)), ('  password: ' + (Quote-Yaml $Answers.password)),
            '  listen_port: 45000')
        if ($Answers.share) { $lines += 'shares:', '  directories:', ('    - ' + (Quote-Yaml $Answers.output)) }
        [IO.File]::WriteAllText($Yaml, ($lines -join "`r`n") + "`r`n", $Utf8)
    }
    $settings = [ordered]@{}
    if (Test-Path -LiteralPath $Config) {
        foreach ($item in ([IO.File]::ReadAllText($Config) | ConvertFrom-Json).PSObject.Properties) { $settings[$item.Name] = $item.Value }
    }
    $settings['slskd_url'] = "http://127.0.0.1:$WebPort"
    $settings['slskd_executable'] = Join-Path $SlskdDir 'slskd.exe'
    $settings['slskd_config_path'] = $Yaml
    if (-not $settings.Contains('slskd_download_dir') -or (Test-OwnYaml)) { $settings['slskd_download_dir'] = $downloads }
    $settings['gui_playlist_output_dir'] = $Answers.output
    $settings['auto_start_slskd'] = $true
    $settings['prompt_for_web_credentials'] = $false
    $settings['setup_complete'] = $true
    [IO.File]::WriteAllText($Config, ($settings | ConvertTo-Json -Depth 5), $Utf8)
}

function New-Shortcuts {
    $exe = Join-Path $AppDir 'Soulseek Playlists.exe'
    $shell = New-Object -ComObject WScript.Shell
    foreach ($folder in $Desktop, $StartMenu) {
        $link = $shell.CreateShortcut((Join-Path $folder 'Soulseek Playlists.lnk'))
        $link.TargetPath = $exe; $link.WorkingDirectory = $AppDir; $link.IconLocation = "$exe,0"; $link.Save()
    }
}

function Install-All($Answers, [scriptblock]$Report) {
    & $Report 'Dosyalar kontrol ediliyor…' 10
    Test-Files
    Stop-Installed
    & $Report 'slskd kuruluyor…' 25
    Expand-Into (Join-Path $Here 'slskd-win-x64.zip') $SlskdDir ''
    & $Report 'Soulseek Playlists kuruluyor…' 50
    Expand-Into (Join-Path $Here 'Soulseek-Playlists-Windows.zip') $AppDir 'Soulseek Playlists'
    & $Report 'Ayarlar yazılıyor…' 80
    Write-Settings $Answers
    New-Shortcuts
}

function Get-LoginState([int]$Seconds, [scriptblock]$Wait) {
    # slskd'yi başlatır ve Soulseek hesabının bağlandığını doğrular: 'ok', 'login' veya 'unknown'.
    $text = [IO.File]::ReadAllText($Yaml)
    $web = [regex]::Match($text, "(?m)^    password: '(.*)'\r?$").Groups[1].Value.Replace("''", "'")
    Start-Process -FilePath (Join-Path $SlskdDir 'slskd.exe') -ArgumentList ('--config "' + $Yaml + '"') -WorkingDirectory $SlskdDir -WindowStyle Hidden
    $base = "http://127.0.0.1:$WebPort/api/v0"; $token = $null; $end = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $end) {
        & $Wait
        try {
            if (-not $token) {
                $body = @{ username = 'slskd'; password = $web } | ConvertTo-Json
                $token = (Invoke-RestMethod -Uri "$base/session" -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 4).token
            }
            $head = @{ Authorization = "Bearer $token" }
            if ((Invoke-RestMethod -Uri "$base/server" -Headers $head -TimeoutSec 4).isLoggedIn) { return 'ok' }
            foreach ($entry in Invoke-RestMethod -Uri "$base/logs" -Headers $head -TimeoutSec 4) {
                if ($entry.message -match 'INVALIDPASS|invalid (username|password)|login (was )?rejected') { return 'login' }
            }
        } catch { }
    }
    'unknown'
}

if ($TestAnswers) {
    Install-All ($TestAnswers | ConvertFrom-Json) { param($text, $percent) Write-Output "$percent $text" }
    return
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$foreign = (Test-Path -LiteralPath $Yaml) -and -not (Test-OwnYaml)
$form = New-Object Windows.Forms.Form
$form.Text = 'Soulseek Playlists kurulumu'
$form.ClientSize = New-Object Drawing.Size(560, 500)
$form.FormBorderStyle = 'FixedDialog'; $form.MaximizeBox = $false; $form.StartPosition = 'CenterScreen'
$form.Font = New-Object Drawing.Font('Segoe UI', 10)
$form.AutoScaleMode = 'Dpi'

function Add-Control($Type, $Text, $X, $Y, $W, $H) {
    $control = New-Object "Windows.Forms.$Type"
    $control.Text = $Text
    $control.SetBounds($X, $Y, $W, $H)
    $form.Controls.Add($control)
    $control
}
[void](Add-Control Label 'Soulseek hesabı' 20 15 520 22)
[void](Add-Control Label ('Kendinize yeni bir ad ve şifre yazın; ayrıca kayıt gerekmez. Başka yerde kullandığınız bir şifreyi seçmeyin. ' +
    'Var olan Soulseek hesabınız varsa onu da yazabilirsiniz.') 20 38 520 42)
[void](Add-Control Label 'Kullanıcı adı' 20 90 120 24)
$user = Add-Control TextBox '' 150 87 390 26
[void](Add-Control Label 'Şifre' 20 124 120 24)
$password = Add-Control TextBox '' 150 121 390 26
$password.UseSystemPasswordChar = $true
[void](Add-Control Label 'Şifre (tekrar)' 20 158 120 24)
$again = Add-Control TextBox '' 150 155 390 26
$again.UseSystemPasswordChar = $true
if ($foreign) {
    foreach ($box in $user, $password, $again) { $box.Enabled = $false }
    $user.Text = 'Bu bilgisayardaki slskd ayarı kullanılacak'
}
[void](Add-Control Label 'İnen playlistlerin klasörü' 20 200 520 22)
$output = Add-Control TextBox (Join-Path $Music 'Soulseek Playlists') 20 223 420 26
$browse = Add-Control Button 'Seç…' 450 221 90 30
$browse.Add_Click({
    $dialog = New-Object Windows.Forms.FolderBrowserDialog
    $dialog.SelectedPath = $output.Text
    if ($dialog.ShowDialog($form) -eq 'OK') { $output.Text = $dialog.SelectedPath }
})
[void](Add-Control Label 'Bu klasör Soulseek''te paylaşılsın mı?' 20 266 520 22)
$yes = Add-Control RadioButton 'Evet: klasördeki her dosyayı bütün Soulseek kullanıcıları görebilir ve indirebilir' 30 290 510 24
$no = Add-Control RadioButton 'Hayır: hiçbir şey paylaşma (birçok kullanıcı size dosya vermeyebilir)' 30 316 510 24
if ($foreign) { $yes.Enabled = $false; $no.Enabled = $false; $no.Checked = $true }
$status = Add-Control Label 'Yalnızca indirme ve paylaşma hakkınız olan içerikleri kullanın.' 20 356 520 60
$bar = Add-Control ProgressBar '' 20 420 520 12
$install = Add-Control Button 'Kur' 340 448 95 34
$close = Add-Control Button 'Vazgeç' 445 448 95 34
$close.Add_Click({ $form.Close() })
$form.AcceptButton = $install

$report = { param($text, $percent) $status.ForeColor = 'Black'; $status.Text = $text; $bar.Value = $percent; [Windows.Forms.Application]::DoEvents() }
$pause = { foreach ($i in 1..10) { Start-Sleep -Milliseconds 100; [Windows.Forms.Application]::DoEvents() } }
$form.Add_FormClosing({ if (-not $close.Enabled) { $_.Cancel = $true } })
$install.Add_Click({
    $problem = ''
    if (-not $foreign) {
        if ($user.Text -notmatch '^[\x21-\x7e]([\x20-\x7e]{0,28}[\x21-\x7e])?$') { $problem = 'Kullanıcı adında yalnızca İngilizce harf, rakam ve işaret kullanın (en çok 30).' }
        elseif ($password.Text -notmatch '^[\x21-\x7e]{6,}$') { $problem = 'Şifre en az 6 karakter olsun; boşluk ve Türkçe harf kullanmayın.' }
        elseif ($password.Text -cne $again.Text) { $problem = 'İki şifre aynı değil.' }
        elseif (-not $yes.Checked -and -not $no.Checked) { $problem = 'Klasörün paylaşılıp paylaşılmayacağını seçin.' }
    }
    if (-not $problem -and -not [IO.Path]::IsPathRooted($output.Text)) { $problem = 'Playlist klasörünü seçin.' }
    if ($problem) { $status.ForeColor = 'Firebrick'; $status.Text = $problem; return }
    $install.Enabled = $false; $close.Enabled = $false
    try {
        Install-All @{ user = $user.Text; password = $password.Text; output = $output.Text.TrimEnd('\'); share = $yes.Checked } $report
        $state = 'skipped'
        if (-not $foreign) {
            & $report 'Soulseek''e bağlanılıyor… Windows güvenlik duvarı sorarsa "İzin ver" deyin.' 90
            $state = Get-LoginState 60 $pause
        }
        $bar.Value = 100
        if ($state -eq 'login') {
            $status.ForeColor = 'Firebrick'
            $status.Text = 'Program kuruldu, ama Soulseek bu ad ve şifreyi kabul etmedi. Ad başkasına ait olabilir: farklı bir ad yazıp yeniden Kur''a basın.'
            $bar.Value = 0
            return
        }
        Start-Process -FilePath (Join-Path $AppDir 'Soulseek Playlists.exe') -WorkingDirectory $AppDir
        $status.ForeColor = 'DarkGreen'
        $status.Text = if ($state -eq 'unknown') { 'Kuruldu. Soulseek bağlantısı henüz doğrulanamadı; açılan programın üst satırındaki durumu izleyin.' }
                       else { 'Kurulum tamam. Masaüstündeki "Soulseek Playlists" simgesinden açabilirsiniz.' }
        $close.Text = 'Kapat'
    } catch {
        $status.ForeColor = 'Firebrick'
        $status.Text = 'Kurulamadı: ' + $_.Exception.Message
        $bar.Value = 0
    } finally {
        $close.Enabled = $true
        if ($close.Text -ne 'Kapat') { $install.Enabled = $true }
    }
})
[void]$form.ShowDialog()
