@echo off
echo ========================================================
echo   Sinh lai toan bo anh PlantUML vao thu muc figures/
echo ========================================================
cd /d "%~dp0"
java -DPLANTUML_LIMIT_SIZE=8192 -jar plantuml.jar -tpng -charset UTF-8 -o ../figures uml/*.puml
echo.
echo [OK] Da cap nhat toan bo 46 anh vao thu muc figures/!
pause
