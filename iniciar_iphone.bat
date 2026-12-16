@echo off
rem Arranca el programa del examen con el iPhone como cámara fija.
rem Uso: iniciar_iphone.bat "ipcamera:///#eyJ1cmwi..."   (el enlace que muestra la app IP Camera Lite)
rem Sin enlace usa solo la webcam. Cierra con calma el programa anterior, así la app del iPhone no se cuelga.
cd /d "%~dp0"
python scripts\iniciar_con_iphone.py %*
pause
