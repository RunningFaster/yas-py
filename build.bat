@echo off
setlocal

if not defined PYTHON (
    where python >nul 2>nul && (set "PYTHON=python") || (set "PYTHON=py")
)

echo [build] using %PYTHON%
%PYTHON% -m pip install -r requirements.txt -i http://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com || exit /b 1
%PYTHON% -m compileall -q yas_genshin || exit /b 1
%PYTHON% -c "from yas_genshin.cli import build_parser; build_parser(); print('build ok')" || exit /b 1
echo [build] done
