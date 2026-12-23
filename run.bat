@echo off
setlocal

if not defined PYTHON (
    where python >nul 2>nul && (set "PYTHON=python") || (set "PYTHON=py")
)

%PYTHON% -m yas_genshin %*
