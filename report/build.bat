@echo off
REM Build CO4033 Final Project Report using MiKTeX (pdflatex)
cd /d "%~dp0"
echo === Pass 1 of 2: Generating PDF and auxiliary references ===
pdflatex -interaction=nonstopmode main.tex
if errorlevel 1 (
    echo [ERROR] Pass 1 failed. Check main.log for details.
    pause
    exit /b 1
)
echo === Pass 2 of 2: Resolving TOC, List of Figures/Tables, and cross-refs ===
pdflatex -interaction=nonstopmode main.tex
if errorlevel 1 (
    echo [ERROR] Pass 2 failed. Check main.log for details.
    pause
    exit /b 1
)
echo === SUCCESS: main.pdf generated cleanly! ===
pause
