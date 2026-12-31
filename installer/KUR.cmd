@echo off
rem Soulseek Playlists kurulumu. Cift tiklayin; yonetici izni gerekmez.
if not exist "%~dp0dosyalar\kur.ps1" (
  echo "dosyalar" klasoru bulunamadi. USB'deki klasorun tamamini kullanin.
  pause
  exit /b 1
)
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0dosyalar\kur.ps1"
