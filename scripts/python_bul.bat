@echo off
rem PYEXE degiskenine Python 3.10+ komutunu yazar; bulamazsa PYEXE bos kalir.
rem Windows'un Microsoft Store kisayolu (sahte python.exe) gercek Python sayilmaz.
set "PYEXE="
call :komut py -3
call :komut python
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do call :yol "%%~D\python.exe"
for /d %%D in ("%ProgramFiles%\Python3*") do call :yol "%%~D\python.exe"
exit /b 0

:komut
if defined PYEXE exit /b 0
%* -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PYEXE=%*"
exit /b 0

:yol
if defined PYEXE exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set PYEXE="%~1"
exit /b 0
