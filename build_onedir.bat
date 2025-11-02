@echo off
setlocal enabledelayedexpansion

set SCRIPT=processar_fotos 2.0.py
set FFMPEG=vendor\ffmpeg\bin\ffmpeg.exe

if not exist "%SCRIPT%" (
  echo [ERRO] Nao encontrei "%SCRIPT%". Coloque este .bat na mesma pasta do script.
  pause
  exit /b 1
)

if not exist "%FFMPEG%" (
  echo [ERRO] Nao encontrei "%FFMPEG%".
  echo Baixe um build portatil do FFmpeg (essentials), extraia e deixe em vendor\ffmpeg\bin\ffmpeg.exe
  pause
  exit /b 1
)

echo Limpando build/dist...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo Gerando executavel ONEDIR (pasta)...
pyinstaller --clean "EditorMetadados_onedir.spec"

echo.
echo ==== PRONTO! ====
echo O executavel esta em: dist\EditorMetadados\EditorMetadados.exe
pause
