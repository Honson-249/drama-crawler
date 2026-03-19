@echo off
chcp 65001 >nul
REM 红果短剧爬虫 - 定时任务执行脚本
REM 用于 Windows 任务计划程序

cd /d "%~dp0..\.."

REM 日志文件路径
set LOG_FILE=logs\scheduled_task_%date:~0,4%%date:~5,2%%date:~8,2%.log
set TODAY=%date:~0,4%-%date:~5,2%-%date:~8,2%
set EXPORT_FILE=data\drama_%TODAY%.csv

echo ============================================
echo 红果短剧爬虫 - 定时任务
echo 执行时间：%date% %time%
echo 日志文件：%LOG_FILE%
echo ============================================

REM 执行爬虫（输出重定向到日志文件）
REM 任务计划程序运行时已自动阻止睡眠，无需额外设置
echo [爬虫] 开始执行...
python scripts\run_all.py >> "%LOG_FILE%" 2>&1
echo [爬虫] 执行完成

echo.
echo ============================================
echo [导出] 开始校验并导出数据...
echo ============================================

REM 执行数据校验与导出
python scripts\verify_and_export.py --date %TODAY% --output %EXPORT_FILE% >> "%LOG_FILE%" 2>&1

echo.
echo ============================================
echo 任务执行完成
echo 导出文件：%EXPORT_FILE%
echo ============================================
