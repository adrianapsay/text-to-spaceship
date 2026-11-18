@echo off
rem TEXT-TO-SPACESHIP from the terminal (Windows). The app must be running (start.cmd).
rem Usage: t2s --help    or    t2s design new "A 3U CubeSat that images California wildfires" --defaults
setlocal
call "%~dp0tools\env.cmd" || exit /b 1
where uv >nul 2>nul || (echo First run setup.cmd: it sets up everything the app needs in this folder. & exit /b 1)
uv run --quiet --frozen --directory "%~dp0backend" python run_cli.py %*
