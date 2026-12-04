@echo off
rem LAPTOP KURULUMU: masaustune "Fiyat Yonetimi" kisayolunu koyar (bir kez calistirin).
rem Kisayol, dukkanin aginda kasayi kendisi bulur; kasanin IP adresi degisse bile calisir.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0fiyat_yonetimi.ps1" -Kur
