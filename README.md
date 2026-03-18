# 红果短剧 APP 爬虫

使用 Appium 模拟手机操作，抓取红果短剧 APP 内「漫剧榜」的 **推荐 / 热播 / 新剧** 各 TOP 100（可配置）。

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

若本机尚未安装 Android 模拟器，可任选其一。

### 其他模拟器（比 Android Studio 更轻、更流畅）

若觉得 Android Studio 自带的 AVD 太卡，可用以下第三方模拟器，一般更省资源、启动更快：

| 模拟器 | 说明 | adb 连接方式 |
|--------|------|--------------|
| **夜神模拟器 (NoxPlayer)** | 国内常用，资源占用相对可控 | 多数版本默认 `adb connect 127.0.0.1:62001` |
| **雷电模拟器 (LDPlayer)** | 轻量、启动快 | 常见端口 `5555` 或 `7555`，在模拟器「设置」里可查 adb 端口，然后 `adb connect 127.0.0.1:端口` |
| **MuMu 模拟器 (网易)** | MuMu 6 / MuMu 12 等，支持多开 | 安装后可在设置中查看 adb 端口，或尝试 `127.0.0.1:16384`（MuMu 12 常见） |
| **应用宝模拟器 / 腾讯手游助手** | 你已在用应用宝打开红果时，可直接用其自带模拟器 | 启动模拟器后，在应用宝/助手设置里查看 adb 端口并 `adb connect` |

**使用步骤**：安装并启动模拟器 → 在模拟器内安装红果短剧 APK（或从应用宝里装）→ 用 `adb connect 127.0.0.1:端口` 连接（端口以各模拟器说明为准）→ 执行 `adb devices` 确认状态为 `device` → 运行 `python scripts/run_all.py`。

**雷电模拟器 (LDPlayer) 连接 adb**：① 确保雷电已完全启动到桌面。② 在雷电**设置 → 其他设置**里打开「ADB 调试」→「开启本地连接」，**保存设置**后必要时重启雷电。③ 在雷电「模拟信息」里确认 **ADB 调试端口**（如 `emulator-5554`）。④ 在项目 `.env` 中设置 `DEVICE_ID=emulator-5554`（与模拟信息一致），并设置 `ANDROID_HOME=D:\leidian\LDPlayer9`（你的雷电安装目录，使用其自带 adb）。⑤ **先关掉已运行的 Appium**，再在**新开终端**执行：`set ANDROID_HOME=D:\leidian\LDPlayer9` 与 `npx appium`，等 Appium 启动后，在**另一终端**执行 `python scripts/run_all.py`。若 `adb devices` 里该设备仍为 **offline**（雷电已知兼容问题），请改用**夜神模拟器**（见下）。

**夜神模拟器 (NoxPlayer)**：雷电一直 offline 时推荐改用夜神。① 安装夜神：运行 `.\scripts\install_nox.ps1` 打开官网下载，或访问 [夜神官网](https://www.yeshen.com/) 下载安装。② 启动夜神，在模拟器内安装红果短剧 APK。③ 在项目根目录执行 `python scripts/run_all.py`，脚本会**自动尝试连接** `127.0.0.1:62001`（夜神默认端口），连接成功后直接开始爬取。`.env` 中 **DEVICE_ID** 留空即可。

**夜神使用与排错**（用夜神爬漫剧榜时请按下面顺序检查）：

1. **环境**：先执行 `.\scripts\check_env.ps1`，确保已安装 **Appium** 和 **UiAutomator2 驱动**（`appium driver install uiautomator2`）。若报错「Could not find a driver for UiAutomator2」，在终端执行：`appium driver install uiautomator2`。
2. **启动顺序**：**先启动夜神模拟器**并进入桌面 → 再运行 `python scripts/run_all.py`（脚本会先尝试 `adb connect 127.0.0.1:62001`，再启动 Appium、跑爬虫）。若先跑脚本再开夜神，会报「Could not find a connected Android device」。
3. **端口**：单开夜神默认 adb 端口为 **62001**；多开时第二台为 62025、第三台 62026 等。若用多开，需先手动 `adb connect 127.0.0.1:62025`，并在 `.env` 中设置 `DEVICE_ID=127.0.0.1:62025`。
4. **红果 APP 启动方式**：`.env` 中 **APP_ACTIVITY** 建议**留空**，由爬虫通过 `activate_app` 附着已安装的红果，避免「No activity found」或「SplashActivity does not exist」（不同 APK 版本主 Activity 可能不同）。
5. **若仍报「无法连接 4723」**：说明 Appium 未启动。可先在新终端执行 `npx appium`，等出现 "Welcome to Appium" 后再执行 `python scripts/run_all.py`；或直接使用 `run_all.py`，它会自动在后台启动 Appium。

**注意**：本机仍需安装 **Android SDK 的 platform-tools**（含 `adb`），用于连接上述模拟器。若已装过 Android Studio，可直接用其自带 `adb`（如 `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`）；若未装，可单独下载 [platform-tools](https://developer.android.com/studio/releases/platform-tools)。

### Android Studio / 官方 SDK 方式

1. **Android Studio**  
   安装 [Android Studio](https://developer.android.com/studio)，在 **Device Manager** 中新建虚拟设备（推荐 Pixel 6、API 34），并设置环境变量 `ANDROID_HOME` 为 SDK 路径（如 `C:\Users\你的用户名\AppData\Local\Android\Sdk`）。

2. **仅命令行 SDK**  
   从 [Command line tools only](https://developer.android.com/studio#command-line-tools-only) 下载 Windows 版，解压并按要求放置到 `android\cmdline-tools\latest`，设置 `ANDROID_SDK_ROOT`，然后安装 platform-tools、emulator 和 system-image，再用 avdmanager 创建 AVD。

**创建并启动模拟器**（仅针对上述 Android SDK 方式，需已安装 SDK 与至少一个 system-image）：

```powershell
.\scripts\setup_emulator.ps1
```

脚本会创建名为 `Hongguo_AVD` 的虚拟设备（若不存在）并启动。首次启动约需 1～2 分钟，等终端提示「模拟器已就绪」即可。

**安装红果短剧**：将红果短剧的 `.apk` 或 `.xapk` 放在项目根目录下，然后执行：

```powershell
.\scripts\install_apk.ps1
```

脚本会自动在项目根目录查找 `.apk`/`.xapk`，解压（若为 xapk）并安装到当前已连接的设备或模拟器。

> **提示**：若从模拟器自带商店下载的版本没有「漫剧榜」，请从官网或应用宝/华为等应用商店下载完整版 APK 再安装。详见下文「[模拟器安装的 APK 没有「漫剧榜」怎么办？](#模拟器安装的-apk-没有漫剧榜怎么办)」。

## 配置

1. 复制 `.env.example` 为 `.env`。
2. 在真机或模拟器上安装红果短剧 APP。
3. 确认包名与主 Activity（可选）：
   - 打开 APP 后执行：`adb shell dumpsys window | findstr mCurrentFocus`
   - 将包名填入 `APP_PACKAGE`，主 Activity 填入 `APP_ACTIVITY`（不填则用 `noReset` 附着已安装 APP）。
4. 若使用多设备，在 `.env` 中设置 `DEVICE_ID`（`adb devices` 中的设备 ID）。
5. **写入 MySQL**：在 `.env` 中配置 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_DATABASE=crawler`。首次使用请先执行 **初始化数据库表结构**：`python scripts/init_db.py`，会创建库 `crawler` 和表 `short_drama`；之后爬虫运行时会自动将结果写入该表。

## 运行前准备

1. 启动 Android 模拟器或连接真机，确保 `adb devices` 能看到设备。
2. 在终端启动 Appium Server（默认 4723 端口）：
   ```bash
   appium
   ```
   或 `npx appium`。
3. 进入路径为：打开 APP 进入**剧场页** → 点击「**排行榜**」→ 点击「**漫剧榜**」（推荐/热播/新剧三 Tab）。若入口或 Tab 文案与默认不一致，在 `config/settings.py` 中修改 `ENTRY_MANJU_TEXT`（第一步，默认「排行榜」）、`ENTRY_RANK_TEXT`（第二步，默认「漫剧榜」）、`TAB_TEXTS`。若列表结构不同，需用 Appium Inspector 或 `page_source` 调整 `src/parser.py` 中的选择器。

## 运行爬虫

### 一键运行（推荐）

在项目根目录执行一键脚本，会自动检查 adb 设备、按需启动 Appium、再运行爬虫：

```bash
python scripts/run_all.py
```

若提示「当前没有可用的设备」，说明 `adb devices` 里没有状态为 `device` 的模拟器/真机。请先启动你用来打开红果短剧的那台模拟器（如应用宝/Android Studio），等模拟器完全进入桌面后，再执行上述命令。每榜条数可通过 `--top` 指定，例如：

```bash
python scripts/run_all.py --top 50
```

### 手动运行

若已确认设备在线且 Appium 已启动，也可直接执行：

```bash
python scripts/run_crawler.py
```

每榜默认抓取 100 条，可通过 `--top` 指定：

```bash
python scripts/run_crawler.py --top 50
```

输出：

- **数据**：CSV 同上；若已配置 MySQL，会同时写入库 `crawler` 表 `short_drama`（字段含 batch_date、board_name、rank_num、drama_title、metric_value 等，见目标表结构）。
- **日志**：`logs/crawler_YYYYMMDD.log`。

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
├── Dockerfile            # 爬虫运行镜像（连接 Appium）
├── docker-compose.yml    # Android 模拟器 + 爬虫编排
├── .dockerignore
├── requirements.txt
├── .env.example
├── config/
│   └── settings.py      # 配置与 UI 占位
├── src/
│   ├── driver.py        # Appium Driver 创建
│   ├── parser.py        # 列表项解析
│   ├── crawler.py       # 主流程与保存
│   └── db.py            # MySQL 写入（short_drama 表）
├── scripts/
│   ├── check_env.ps1    # 环境检查
│   ├── setup_emulator.ps1  # 创建并启动 Android 模拟器
│   ├── install_apk.ps1  # 从项目内 .xapk/.apk 安装到设备
│   ├── init_db.py       # 初始化数据库表结构（crawler.short_drama）
│   ├── wait_for_appium.py  # Docker 中等待 Appium 就绪
│   └── run_crawler.py   # 入口
├── data/                # 输出 CSV
└── logs/                # 日志
```

## 模拟器安装的 APK 没有「漫剧榜」怎么办？

部分渠道（尤其是模拟器自带应用商店、或某些第三方下载的 APK）可能是**精简版/旧版**，没有「漫剧榜」入口。可按下面顺序排查和处理：

1. **换 APK 来源（优先）**
   - 从 **红果短剧官网**、**应用宝**、**华为/小米/OPPO/vivo 应用商店** 下载正式版 APK。
   - 将新 APK 放到项目根目录，重新执行 `.\scripts\install_apk.ps1` 安装到当前模拟器/真机，再运行爬虫。

2. **确认入口名称是否变化**
   - 有的版本里榜单不叫「漫剧榜」，而是「榜单」「排行」或藏在「发现」→「榜单」等。
   - 在 `config/settings.py` 中修改 `ENTRY_MANJU_TEXT`（第一步，默认「排行榜」）和 `ENTRY_RANK_TEXT`（第二步，默认「漫剧榜」），与当前 APP 界面一致。
   - 爬虫会先点 `ENTRY_MANJU_TEXT` 再点 `ENTRY_RANK_TEXT`（例如剧场页 → 排行榜 → 漫剧榜）。

3. **用真机确认并导出 APK**
   - 在安卓真机的应用商店安装红果短剧，确认是否有漫剧榜。
   - 若有，可用「应用分享」「APK 提取」等工具从真机导出 APK，再把该 APK 装到模拟器上使用。

4. **用 Appium Inspector 核对界面**
   - 在模拟器/真机上打开红果短剧，用 Appium Inspector 连接并抓取**首页/发现页**的控件树。
   - 查看榜单入口的实际 `text` / `content-desc` / `resource-id`，据此修改 `config/settings.py` 中的 `ENTRY_MANJU_TEXT`、`ENTRY_RANK_TEXT`；若界面结构不同，还需调整 `src/parser.py` 中的选择器。

5. **备用思路：Web 或接口**
   - 若红果短剧有网页版或公开的榜单接口，可单独写一个不依赖 APP 的爬取脚本（如 `requests` 抓接口），作为无漫剧榜时的补充方案（需自行探索接口与反爬策略）。

## 注意事项

- 红果短剧若更新界面，选择器可能失效，需更新 `config/settings.py` 或 `src/parser.py`。
- 首次运行建议先手动在 APP 内进入漫剧榜，确认入口与 Tab 文本后再跑脚本。
