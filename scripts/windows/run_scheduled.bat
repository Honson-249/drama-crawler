@echo off
chcp 65001 >nul
REM 红果短剧爬虫 - 定时任务执行脚本
REM 用于 Windows 任务计划程序

cd /d "%~dp0..\.."

REM 日志文件路径
set LOG_FILE=logs\scheduled_task_%date:~0,4%%date:~5,2%%date:~8,2%.log

echo ============================================
echo 红果短剧爬虫 - 定时任务
echo 执行时间：%date% %time%
echo 日志文件：%LOG_FILE%
echo ============================================

REM 执行爬虫（输出重定向到日志文件）
REM 任务计划程序运行时已自动阻止睡眠，无需额外设置
python scripts\run_all.py >> "%LOG_FILE%" 2>&1

echo.
echo ============================================
echo 任务执行完成
echo ============================================
