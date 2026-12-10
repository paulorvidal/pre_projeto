@echo off
setlocal
pushd "%~dp0" || exit /b 1

set "PYTHON_PROJETO=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
if exist "%PYTHON_PROJETO%" (
    "%PYTHON_PROJETO%" -B -X utf8 ".\pre_projeto\painel_experimentos.py" %*
) else (
    python -B -X utf8 ".\pre_projeto\painel_experimentos.py" %*
)
set "CODIGO_SAIDA=%ERRORLEVEL%"
popd

if not "%CODIGO_SAIDA%"=="0" (
    echo A simulacao encontrou um erro. Confira a mensagem acima.
    pause
)
exit /b %CODIGO_SAIDA%
