# AutoSaveArtist

自动保存助手 —— 检测绘图软件运行后定时替你按下保存快捷键，再也不用担心忘记 Ctrl+S。

支持 **SAI / SAI2 / Photoshop / CSP / 优动漫**，可自定义添加任意软件。

## 特性

- 🖥️ 系统托盘后台运行，最小化不占任务栏
- ⏱️ 自定义保存间隔（支持小数，如 1.5 分钟）
- 🔧 每款软件独立开关 + 独立快捷键设置
- 🟢 实时显示软件运行状态
- 🚀 支持开机自启
- 🎨 暗色主题，简洁界面

## 截图

> 运行 `run.bat` 或双击 `AutoSaveArtist.exe` 启动

## 安装 & 运行

### 方式一：直接运行 exe（推荐）

下载 [Releases](../../releases) 中的 `AutoSaveArtist.exe`，双击运行即可，无需安装 Python。

### 方式二：源码运行

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 运行
python main.py
```

或直接双击 `install_deps.bat` → `run.bat`。

### 方式三：自行打包

```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --name AutoSaveArtist main.py
```

## 使用方法

1. 启动后程序进入系统托盘，双击托盘图标或右键「显示主窗口」打开设置
2. 设置全局保存间隔（默认 10 分钟）
3. 每款软件可单独开关、修改快捷键
4. 点击「＋ 添加软件」添加新的绘图软件（需填写进程名）
5. 关闭窗口即最小化到托盘，不会退出

> 优动漫的进程名可能为 `CLIPStudioPaint.exe`，如不生效请在任务管理器中确认后修改。

## 依赖

- Python 3.10+
- customtkinter
- psutil
- pywin32
- pystray
- pillow
- keyboard
