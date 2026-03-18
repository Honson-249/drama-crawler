# 红果短剧 APP 爬虫

使用 Appium 模拟手机操作，抓取红果短剧 APP 内各大榜单数据（推荐/热播/漫剧/新剧/必看/收藏/热搜），支持子榜（总榜/女频/男频等），每榜默认抓取 TOP 100（可配置）。

## 环境要求

- **Node.js** v18+（运行 Appium Server）
- **Java JDK** 8+
- **Android SDK**（`ANDROID_HOME`、adb）
- **Android 模拟器或真机**（已连接并开启 USB 调试）
- **Appium Server** 与 **UIAutomator2** 驱动
- **Python 3.8+** 与 **Appium-Python-Client**

## 环境检查

在项目根目录执行（PowerShell）：

```powershell
.\scripts\check_env.ps1
```

根据输出补齐缺失项。常见步骤：

- 安装 Node：<https://nodejs.org/>
- 安装 JDK 并设置 `JAVA_HOME`
- 安装 Android Studio / SDK，设置 `ANDROID_HOME`，并确保 `platform-tools` 在 PATH
- 安装 Appium：`npm i -g appium`
- 安装 Android 驱动：`appium driver install uiautomator2`
- 安装 Python 依赖：`pip install -r requirements.txt`

## 安装模拟器与红果短剧 APK

若本机尚未安装 Android 模拟器，可任选其一：

| 模拟器 | 说明 | adb 连接方式 |
|--------|------|--------------|
| **夜神模拟器 (NoxPlayer)** | 资源占用可控，兼容性好 | `adb connect 127.0.0.1:62001` |
| **雷电模拟器 (LDPlayer)** | 轻量、启动快 | `adb connect 127.0.0.1:5555` |
| **MuMu 模拟器** | 支持多开 | `adb connect 127.0.0.1:16384` |

**使用步骤**：
1. 安装并启动模拟器
2. 在模拟器内安装红果短剧 APK
3. 执行 `adb devices` 确认状态为 `device`
4. 运行 `python scripts/run_all.py`

**注意**：需安装 Android SDK 的 platform-tools（含 adb）。若已装 Android Studio 可直接使用；否则从 [platform-tools](https://developer.android.com/studio/releases/platform-tools) 单独下载。

### Android Studio 模拟器（可选）

使用 Android Studio 创建模拟器：

```powershell
.\scripts\setup_emulator.ps1
```

脚本会创建名为 `Hongguo_AVD` 的虚拟设备并启动。

**安装 APK**：将 `.apk` 或 `.xapk` 放在项目根目录，然后执行：

```powershell
.\scripts\install_apk.ps1
```

## 配置

1. 复制 `.env.example` 为 `.env`。
2. 在模拟器上安装红果短剧 APP。
3. 确认包名（可选）：打开 APP 后执行 `adb shell dumpsys window | findstr mCurrentFocus`
4. **写入 MySQL**：配置 `MYSQL_HOST`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_DATABASE`。首次使用先执行 `python scripts/init_db.py` 初始化表结构。

## 运行前准备

1. 启动模拟器，确保 `adb devices` 能看到设备
2. 脚本会自动启动 Appium Server 并运行爬虫

**注意**：运行前请手动打开 APP 进入剧场页，确认有「排行榜」→「漫剧榜」入口。若界面不同，需在 `config/settings.py` 中调整配置。

## 运行爬虫

### 一键运行（推荐）

```bash
python scripts/run_all.py
```

脚本会自动检查设备、启动 Appium、运行爬虫。可通过 `--top` 指定每榜条数：

```bash
python scripts/run_all.py --top 50
```

### 手动运行

若 Appium 已启动，也可直接执行：

```bash
python scripts/run_crawler.py --top 50
```

**输出**：
- 数据：`data/` 目录（CSV 格式）
- 日志：`logs/crawler_YYYYMMDD.log`
- 数据库：若配置 MySQL，会写入 `drama` 表

## Docker 运行与 Linux 服务器部署

项目支持用 Docker 跑 Android 模拟器 + Appium + 爬虫，便于本机一键起环境，也便于部署到 Linux 服务器。

### 本地 Docker 运行（Windows / Mac / Linux）

1. 安装 [Docker](https://docs.docker.com/get-docker/) 与 [Docker Compose](https://docs.docker.com/compose/install/)。
2. 在项目根目录创建 `.env`（可复制 `.env.example`），`APPIUM_SERVER_URL` 留空或设为 `http://android:4723`（compose 会覆盖）。
3. 将红果短剧的 `.xapk` 或 `.apk` 放在项目根目录（compose 会把当前目录挂载到 android 容器的 `/root/hongguo`）。
4. 启动容器（首次会拉取/构建镜像，android 镜像约 2GB+，耗时长）：
   ```bash
   docker compose up -d android
   ```
   **若拉取时报错 `failed to copy ... EOF` 或超时**：多为连 Docker 官方源不稳定。请配置**镜像加速**后再重试：
   - **Windows**：编辑 `C:\ProgramData\Docker\config\daemon.json`（没有则新建），加入：
     ```json
     {
       "registry-mirrors": [
         "https://docker.m.daocloud.io",
         "https://docker.1ms.run"
       ]
     }
     ```
     保存后**重启 Docker Desktop**，再执行 `docker pull budtmo/docker-android:emulator_11.0` 或 `docker compose up -d android`。
   - 若使用阿里云：在[容器镜像服务](https://cr.console.aliyun.com/cn-hangzhou/instances/mirrors)获取专属加速地址，填入 `registry-mirrors`。
5. 等待模拟器与 Appium 就绪（约 2～3 分钟），在 android 容器内安装 APK（仅首次需要）：
   - 若为 **单 APK**：
     ```bash
     docker exec hongguo-android adb -e install -r /root/hongguo/你的安装包.apk
     ```
   - 若为 **XAPK**（需先解压再安装）：
     ```bash
     docker exec hongguo-android sh -c "cd /tmp && unzip -o /root/hongguo/*.xapk && adb -e install-multiple *.apk"
     ```
6. 运行爬虫（会先等待 Appium 再执行）：
   ```bash
   docker compose run --rm crawler
   ```
   结果会写入本机 `data/` 与 `logs/`（已挂载到容器内）。

可选：通过 noVNC 在浏览器打开 `http://localhost:6080` 查看模拟器界面（调试用）。

### 部署到 Linux 服务器

- **要求**：服务器需支持 **KVM**（嵌套虚拟化），否则 Android 模拟器无法在容器内正常启动。常见云主机中，部分机型支持嵌套虚拟化（如 AWS 的 metal 或特定实例类型、GCP 支持嵌套的机型等），需在控制台或文档中确认。
- **步骤**：
  1. 在服务器上安装 Docker 与 Docker Compose，克隆或上传本项目，准备好 `.env` 和红果短剧安装包。
  2. 使用与本地相同的命令：
     ```bash
     docker compose up -d android
     # 等待就绪后安装 APK（同上）
     docker exec hongguo-android sh -c "cd /tmp && unzip -o /root/hongguo/*.xapk && adb -e install-multiple *.apk"
     docker compose run --rm crawler
     ```
  3. 若需定时抓取，可用 crontab 或系统定时任务定期执行 `docker compose run --rm crawler`，或单独起 crawler 容器并循环执行。

- **无 KVM 时的替代**：若服务器没有 KVM，无法在 Docker 内跑模拟器，可改为：
  - 在**有 KVM 的 Linux 机**上跑 `docker compose`（模拟器 + 爬虫）；
  - 或在本机/有 Android 真机的环境跑爬虫，将生成的 `data/*.csv` 同步到服务器。

## 项目结构

```
hongguo-crawler/
├── README.md
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── requirements.txt
├── .env.example
├── .gitignore
│
├── config/
│   └── settings.py       # 配置（榜单、UI 选择器等）
│
├── src/
│   ├── driver.py         # Appium WebDriver 创建
│   ├── db.py             # MySQL 数据库操作
│   ├── crawler/          # 爬虫核心
│   │   ├── core.py       # 主流程控制
│   │   ├── navigation.py # 页面导航
│   │   ├── interaction.py# 交互操作
│   │   ├── export.py     # 数据导出
│   │   └── page_detection.py
│   └── parser/           # 数据解析
│       ├── list_parser.py
│       ├── episode_parser.py
│       └── helpers.py
│
├── scripts/
│   ├── run_all.py        # 一键运行
│   ├── run_crawler.py    # 爬虫入口
│   ├── scheduled_task.py # 定时任务
│   ├── init_db.py        # 数据库初始化
│   └── ...
│
├── docs/                 # 技术文档
├── data/                 # 输出 CSV
└── logs/                 # 日志
```

## 常见问题

### APK 没有「漫剧榜」入口

部分渠道的 APK 是精简版/旧版，没有「漫剧榜」。解决方法：

1. **换 APK 来源**：从红果短剧官网、应用宝下载正式版
2. **确认入口名称**：有的版本叫「榜单」「排行」，在 `config/settings.py` 中修改 `ENTRY_RANK_PAGE_TEXT`
3. **用 Appium Inspector 核对界面**：查看实际元素后调整配置

### 设备连接失败

- 确保模拟器完全启动
- 执行 `adb devices` 确认设备状态为 `device`
- 夜神模拟器默认端口 `62001`，雷电默认 `5555`

### Appium 连接失败

- 确认 Appium Server 已启动（端口 4723）
- 执行 `appium driver install uiautomator2` 安装驱动

## 定时任务

使用 Python 脚本定时运行（每天 0:00 执行）：

```bash
python scripts/scheduled_task.py
```

或指定时间：

```bash
python scripts/scheduled_task.py --time 8:30
```

详见 [docs/README_定时任务.md](docs/README_定时任务.md)

## 技术文档

完整技术架构文档：[docs/technical-architecture.md](docs/technical-architecture.md)
