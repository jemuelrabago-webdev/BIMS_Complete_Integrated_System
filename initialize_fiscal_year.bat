
@echo off
cd /d "C:\Users\HPNT\Desktop\JEMSYSTEMS\BIMS_Complete_Integrated_System"

call venv\Scripts\activate.bat

py manage.py initialize_fiscal_year

deactivate
