# 定时任务设置说明

## 方式一：使用 Python 脚本（推荐开发测试）

```bash
# 默认每天 0:00 执行，启动后先立即执行一次
python scripts/scheduled_task.py

# 每天 8:30 执行
python scripts/scheduled_task.py --time 8:30

# 每天 22:30 执行
python scripts/scheduled_task.py --time 22:30
```

**说明**：
- 启动后会先立即执行一次全量爬取
- 然后等待到设定时间再次执行
- 按 Ctrl+C 停止服务

**注意**：此方式需要一直保持终端运行，适合测试使用。

---

## 方式二：使用 Windows 任务计划程序（推荐生产环境）

### 1. 打开任务计划程序
- 按 `Win + R`，输入 `taskschd.msc`，回车
- 或在开始菜单搜索"任务计划程序"

### 2. 创建基本任务
1. 点击右侧"创建基本任务..."
2. 名称：`红果短剧爬虫`
3. 触发器：选择"每天"
4. 时间：设置为 `00:00:00`
5. 操作：选择"启动程序"
6. 程序/脚本：浏览选择 `run_scheduled.bat` 文件
   - 路径：`d:\dev\projects\hongguo-crawler\scripts\run_scheduled.bat`
7. 起始于（可选）：`d:\dev\projects\hongguo-crawler\`
8. 完成创建

### 3. 高级设置（可选）
创建完成后双击任务，可配置：
- **常规**：勾选"不管用户是否登录都要运行"
- **条件**：取消"只有在计算机使用交流电源时才运行"（笔记本需要）
- **设置**：勾选"如果任务运行时间超过以下时间，请停止任务"，设置为 2 小时

---

## 方式三：使用 nssm 注册为 Windows 服务（高级）

1. 下载 nssm：https://nssm.cc/download
2. 以管理员身份运行 CMD，执行：
```bash
nssm install HongGuoCrawler "D:\Python\python.exe" "d:\dev\projects\hongguo-crawler\scripts\scheduled_task.py"
```
3. 配置服务参数：
   - Application: `D:\Python\python.exe`（你的 Python 路径）
   - Arguments: `scripts\scheduled_task.py`
   - Startup directory: `d:\dev\projects\hongguo-crawler\`
4. 启动服务：
```bash
nssm start HongGuoCrawler
```

---

## 日志查看

爬虫日志默认保存在：
```
d:\dev\projects\hongguo-crawler\logs\crawler_YYYYMMDD.log
```

CSV 数据保存在：
```
d:\dev\projects\hongguo-crawler\data\
```

---

## 修改定时时间

如需修改为其他时间，编辑 `scheduled_task.py` 中的 `next_midnight()` 函数：

```python
def next_run_time():
    """计算距离下一个运行时间还有多少秒"""
    now = datetime.now()
    # 改为每天 6:00 执行
    next_run = now.replace(hour=6, minute=0, second=0, microsecond=0)
    if now >= next_run:
        next_run += timedelta(days=1)
    return (next_run - now).total_seconds()
```
