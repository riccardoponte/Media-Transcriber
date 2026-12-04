@echo off
rem Doppio clic: rimuove "Trascrivi con Media Transcriber" dal menu del tasto destro
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Remove_Context_Menu.ps1"
pause
