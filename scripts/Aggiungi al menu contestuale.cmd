@echo off
rem Doppio clic: aggiunge "Trascrivi con Media Transcriber" al menu del tasto destro (solo utente corrente)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install_Context_Menu.ps1"
pause
