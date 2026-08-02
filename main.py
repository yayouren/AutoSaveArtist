"""
AutoSaveArtist - 自动保存工具
检测绘图软件运行并定时替用户按下保存快捷键
"""

import json
import os
import sys
import time
import threading
import ctypes
from pathlib import Path

import win32gui
import win32process
import win32con
import win32api
import win32event
import winerror

import psutil

import customtkinter as ctk

import pystray
from PIL import Image, ImageDraw

import keyboard as kb

APP_NAME = "AutoSaveArtist"
CONFIG_DIR = Path(os.environ["APPDATA"]) / APP_NAME
CONFIG_FILE = CONFIG_DIR / "config.json"
MUTEX_NAME = "AutoSaveArtist_SingleInstance"

DEFAULT_CONFIG = {
    "interval": 600,
    "master_enabled": True,
    "startup": False,
    "apps": [
        {"name": "SAI",       "process": "sai.exe",                 "shortcut": "ctrl+s", "enabled": True},
        {"name": "SAI2",      "process": "sai2.exe",                "shortcut": "ctrl+s", "enabled": True},
        {"name": "Photoshop", "process": "Photoshop.exe",           "shortcut": "ctrl+s", "enabled": True},
        {"name": "CSP",       "process": "CLIPStudioPaint.exe",       "shortcut": "ctrl+s", "enabled": True},
        {"name": "优动漫",    "process": "UDMPaintPro.exe",           "shortcut": "ctrl+s", "enabled": True},
    ]
}


# ===================== 工具函数 =====================

def load_config():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    save_config(DEFAULT_CONFIG)
    return dict(DEFAULT_CONFIG)


def save_config(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def set_startup(enable: bool):
    key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    if getattr(sys, 'frozen', False):
        cmd = f'"{sys.executable}"'
    else:
        cmd = f'"{sys.executable}" "{os.path.abspath(__file__)}"'

    try:
        reg = win32api.RegOpenKey(win32con.HKEY_CURRENT_USER, key, 0, win32con.KEY_SET_VALUE)
        if enable:
            win32api.RegSetValueEx(reg, APP_NAME, 0, win32con.REG_SZ, cmd)
        else:
            try:
                win32api.RegDeleteValue(reg, APP_NAME)
            except Exception:
                pass
        win32api.RegCloseKey(reg)
    except Exception as e:
        print(f"开机自启设置失败: {e}")


def check_process_running(proc_name: str):
    """仅检查进程是否在运行（轻量）"""
    proc_name_lower = proc_name.lower()
    for proc in psutil.process_iter(['name']):
        try:
            if proc.info['name'] and proc.info['name'].lower() == proc_name_lower:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def get_window_for_process(proc_name: str):
    try:
        target_pid = None
        proc_name_lower = proc_name.lower()
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                if proc.info['name'] and proc.info['name'].lower() == proc_name_lower:
                    target_pid = proc.info['pid']
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        if target_pid is None:
            return None

        result_hwnd = [None]

        def enum_callback(hwnd, _):
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return True
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid == target_pid:
                    if win32gui.GetWindowText(hwnd):
                        result_hwnd[0] = hwnd
                        return False
            except Exception:
                pass
            return True

        win32gui.EnumWindows(enum_callback, None)
        return result_hwnd[0]
    except Exception as e:
        print(f"[get_window] 错误: {e}")
        return None


def send_save_to_window(hwnd, shortcut: str):
    if hwnd is None:
        return False
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.1)

        foreground_hwnd = win32gui.GetForegroundWindow()
        current_thread = win32api.GetCurrentThreadId()
        foreground_tid, _ = win32process.GetWindowThreadProcessId(foreground_hwnd)

        if current_thread != foreground_tid:
            ctypes.windll.user32.AttachThreadInput(current_thread, foreground_tid, True)
            win32gui.SetForegroundWindow(hwnd)
            ctypes.windll.user32.AttachThreadInput(current_thread, foreground_tid, False)
        else:
            win32gui.SetForegroundWindow(hwnd)

        time.sleep(0.05)
        kb.send(shortcut)
        time.sleep(0.05)
        return True
    except Exception as e:
        print(f"发送快捷键失败: {e}")
        return False


# ===================== 自定义 Spinbox =====================

class SpinboxFrame(ctk.CTkFrame):
    """带加减按钮和滚轮支持的数值输入框"""
    def __init__(self, parent, value=10, min_val=1, step=0.5, width=70, on_change=None):
        super().__init__(parent, fg_color="transparent")
        self.min_val = min_val
        self.step = step
        self.on_change = on_change
        self._pending = None

        self.entry = ctk.CTkEntry(self, width=width, height=30,
                                   font=("SimHei",13), justify="center")
        self.entry.pack(side="left")
        self.entry.insert(0, str(value))
        self.entry.bind("<MouseWheel>", self._on_mousewheel)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.entry.bind("<Return>", lambda e: self._commit())

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(side="left", padx=(2, 0))

        self.btn_up = ctk.CTkButton(btn_frame, text="▲", width=20, height=14,
                                     font=("SimHei",8), fg_color="#3a3a3a",
                                     hover_color="#555", command=self._step_up)
        self.btn_up.pack(pady=(0, 0))

        self.btn_down = ctk.CTkButton(btn_frame, text="▼", width=20, height=14,
                                       font=("SimHei",8), fg_color="#3a3a3a",
                                       hover_color="#555", command=self._step_down)
        self.btn_down.pack(pady=(0, 0))

    def _step_up(self):
        val = self.get()
        self.set(val + self.step)
        self._do_callback()

    def _step_down(self):
        val = self.get()
        if val > self.min_val:
            self.set(max(self.min_val, val - self.step))
        self._do_callback()

    def _on_mousewheel(self, event):
        if event.delta > 0:
            self._step_up()
        else:
            self._step_down()

    def _on_focus_out(self, event):
        self._commit()
        self._do_callback()

    def _commit(self):
        raw = self.entry.get().strip()
        try:
            val = float(raw)
        except ValueError:
            val = self.min_val
        if val < self.min_val:
            val = self.min_val
        self.entry.delete(0, "end")
        self.entry.insert(0, str(val))

    def get(self):
        self._commit()
        return float(self.entry.get())

    def set(self, val):
        if val < self.min_val:
            val = self.min_val
        self.entry.delete(0, "end")
        self.entry.insert(0, str(val))

    def _do_callback(self):
        if self._pending:
            self.after_cancel(self._pending)
        self._pending = self.after(300, self._fire_callback)

    def _fire_callback(self):
        if self.on_change:
            self.on_change(self.get())


# ===================== 自动保存后台线程 =====================

class AutoSaveWorker:
    def __init__(self, config_getter):
        self.config_getter = config_getter
        self.last_save_times = {}
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def _loop(self):
        while self.running:
            try:
                cfg = self.config_getter()
                interval = cfg.get("interval", 600)
                if not cfg.get("master_enabled", True):
                    time.sleep(5)
                    continue
                apps = cfg.get("apps", [])
                now = time.time()

                for app in apps:
                    if not app.get("enabled", True):
                        continue
                    name = app["name"]
                    proc = app["process"]
                    shortcut = app.get("shortcut", "ctrl+s")

                    if now - self.last_save_times.get(name, 0) < interval:
                        continue

                    hwnd = get_window_for_process(proc)
                    if hwnd:
                        if send_save_to_window(hwnd, shortcut):
                            self.last_save_times[name] = now
            except Exception as e:
                print(f"[AutoSave] 错误: {e}")

            for _ in range(50):
                if not self.running:
                    break
                time.sleep(0.1)


# ===================== 快捷键监听对话框 =====================

class ShortcutDialog(ctk.CTkToplevel):
    MODIFIER_KEYS = {
        "control_l", "control_r", "ctrl",
        "alt_l", "alt_r", "alt", "meta",
        "shift_l", "shift_r", "shift",
        "win_l", "win_r", "win",
    }

    def __init__(self, parent, callback):
        super().__init__(parent)
        self.callback = callback
        self.result = None
        self.pressed_keys = set()
        self.seen_mods = set()
        self.seen_normal = set()

        self.title("设置快捷键")
        self.geometry("300x160")
        self.resizable(False, False)
        self.grab_set()

        self.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width() - 300) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - 160) // 2
        self.geometry(f"+{px}+{py}")

        self.label = ctk.CTkLabel(self, text="请按下组合键...\n(如 Ctrl+S，按 ESC 取消)",
                                  font=("SimHei",13))
        self.label.pack(pady=(30, 10))

        self.key_display = ctk.CTkLabel(self, text="", font=("SimHei",16, "bold"),
                                         text_color="#4fc3f7")
        self.key_display.pack(pady=5)

        self.bind_all("<KeyPress>", self._on_press)
        self.bind_all("<KeyRelease>", self._on_release)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.focus_force()

    @staticmethod
    def _normalize_mod(key: str):
        key = key.lower()
        if key in ("control_l", "control_r", "ctrl"):
            return "ctrl"
        if key in ("alt_l", "alt_r", "alt", "meta"):
            return "alt"
        if key in ("shift_l", "shift_r", "shift"):
            return "shift"
        if key in ("win_l", "win_r", "win"):
            return "win"
        return key

    def _on_press(self, event):
        key = event.keysym.lower()
        if key == "escape":
            self._cancel()
            return
        self.pressed_keys.add(key)
        if key in self.MODIFIER_KEYS or self._normalize_mod(key) in ("ctrl", "alt", "shift", "win"):
            self.seen_mods.add(self._normalize_mod(key))
        else:
            self.seen_normal.add(key)
        self._update_display()

    def _on_release(self, event):
        key = event.keysym.lower()
        self.pressed_keys.discard(key)
        if not self.pressed_keys:
            if self.seen_mods and self.seen_normal:
                mod_order = ["ctrl", "alt", "shift", "win"]
                mods = [m for m in mod_order if m in self.seen_mods]
                main = sorted(self.seen_normal)[0]
                self.result = "+".join(mods + [main])
                self._finish()
            else:
                self.seen_mods.clear()
                self.seen_normal.clear()
                self.key_display.configure(text="")
                self.label.configure(text="请按下组合键...\n(如 Ctrl+S，按 ESC 取消)")

    def _update_display(self):
        mod_names = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
        mod_order = ["ctrl", "alt", "shift", "win"]
        parts = [mod_names[m] for m in mod_order if m in self.seen_mods]
        for key in sorted(self.pressed_keys):
            kl = key.lower()
            if kl not in self.MODIFIER_KEYS and self._normalize_mod(kl) not in mod_order:
                parts.append(key.upper())
        self.key_display.configure(text=" + ".join(parts) if parts else "")

    def _finish(self):
        self.unbind_all("<KeyPress>")
        self.unbind_all("<KeyRelease>")
        if self.callback:
            self.callback(self.result)
        self.destroy()

    def _cancel(self):
        self.unbind_all("<KeyPress>")
        self.unbind_all("<KeyRelease>")
        if self.callback:
            self.callback(None)
        self.destroy()


# ===================== 添加软件对话框 =====================

class AddAppDialog(ctk.CTkToplevel):
    def __init__(self, parent, callback):
        super().__init__(parent)
        self.callback = callback
        self.shortcut = "ctrl+s"

        self.title("添加软件")
        self.geometry("340x320")
        self.resizable(False, False)
        self.grab_set()

        self.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width() - 340) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - 320) // 2
        self.geometry(f"+{px}+{py}")

        ctk.CTkLabel(self, text="软件名称", font=("SimHei",12)).pack(pady=(15, 0))
        self.name_entry = ctk.CTkEntry(self, width=260, placeholder_text="如: Photoshop")
        self.name_entry.pack(pady=5)

        ctk.CTkLabel(self, text="进程名 (.exe)", font=("SimHei",12)).pack(pady=(5, 0))
        self.proc_entry = ctk.CTkEntry(self, width=260, placeholder_text="如: Photoshop.exe")
        self.proc_entry.pack(pady=5)

        ctk.CTkLabel(self, text="保存快捷键", font=("SimHei",12)).pack(pady=(5, 0))
        self.shortcut_btn = ctk.CTkButton(self, text="Ctrl+S (点击修改)", width=200, height=30,
                                           font=("SimHei", 11),
                                           command=self._pick_shortcut)
        self.shortcut_btn.pack(pady=5)

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=(15, 10))
        ctk.CTkButton(btn_frame, text="取消", width=90, fg_color="gray",
                       font=("SimHei", 11),
                       command=self.destroy).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="确认保存", width=90,
                       font=("SimHei", 11),
                       command=self._confirm).pack(side="left", padx=5)
        self.name_entry.focus()

        # 状态提示
        self.status_label = ctk.CTkLabel(self, text="", font=("SimHei", 11), text_color="#4caf50")
        self.status_label.pack(pady=(0, 5))

    def _pick_shortcut(self):
        def on_result(result):
            if result:
                self.shortcut = result
                display = " + ".join(p.capitalize() for p in result.split("+"))
                self.shortcut_btn.configure(text=display)

        ShortcutDialog(self, on_result)

    def _confirm(self):
        name = self.name_entry.get().strip()
        proc = self.proc_entry.get().strip()
        if not name or not proc:
            self.status_label.configure(text="请填写软件名称和进程名", text_color="#f44336")
            return
        self.callback({
            "name": name,
            "process": proc,
            "shortcut": self.shortcut,
            "enabled": True
        })
        self.status_label.configure(text="✓ 已保存", text_color="#4caf50")
        self.after(800, self.destroy)


# ===================== 软件列表行 =====================

class AppRow(ctk.CTkFrame):
    def __init__(self, parent, app_data, on_delete, on_change):
        super().__init__(parent, fg_color="#2b2b2b", corner_radius=8, height=40)
        self.app_data = app_data
        self.on_delete = on_delete
        self.on_change = on_change

        self.pack_propagate(False)
        self.grid_propagate(False)

        # 软件名
        self.name_label = ctk.CTkLabel(self, text=app_data["name"], width=70, anchor="w",
                                        font=("SimHei",13))
        self.name_label.pack(side="left", padx=(12, 2))

        # 快捷键按钮
        display = " + ".join(p.capitalize() for p in app_data.get("shortcut", "ctrl+s").split("+"))
        self.shortcut_btn = ctk.CTkButton(self, text=display, width=130, height=28,
                                           font=("SimHei",11),
                                           fg_color="#3a3a3a", hover_color="#4a4a4a",
                                           command=self._change_shortcut)
        self.shortcut_btn.pack(side="left", padx=3)

        # 开关
        self.switch = ctk.CTkSwitch(self, text="", width=40, command=self._toggle)
        if app_data.get("enabled", True):
            self.switch.select()
        self.switch.pack(side="left", padx=5)

        # 运行状态指示
        self.status_dot = ctk.CTkLabel(self, text="●", width=20,
                                        font=("SimHei",12), text_color="#555")
        self.status_dot.pack(side="left", padx=2)

        # 删除按钮
        self.del_btn = ctk.CTkButton(self, text="✕", width=28, height=28,
                                      fg_color="transparent", hover_color="#5a2020",
                                      text_color="#999", font=("SimHei",14),
                                      command=self._delete)
        self.del_btn.pack(side="right", padx=5)

    def update_status(self):
        running = check_process_running(self.app_data["process"])
        self.status_dot.configure(text_color="#4caf50" if running else "#555")

    def _change_shortcut(self):
        def on_result(result):
            if result:
                self.app_data["shortcut"] = result
                display = " + ".join(p.capitalize() for p in result.split("+"))
                self.shortcut_btn.configure(text=display)
                self.on_change()

        ShortcutDialog(self.winfo_toplevel(), on_result)

    def _toggle(self):
        self.app_data["enabled"] = self.switch.get()
        self.on_change()

    def _delete(self):
        if self.on_delete:
            self.on_delete(self)


# ===================== 主窗口 =====================

class MainWindow(ctk.CTk):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.app_rows = []
        self.worker = None

        self.title("AutoSaveArtist")
        self.geometry("440x520")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.update_idletasks()
        self.eval('tk::PlaceWindow . center')

        self._build_ui()
        self._refresh_app_list()
        self.worker = AutoSaveWorker(lambda: self.config)

        # 定时刷新运行状态（每3秒）
        self._refresh_status()

    def _build_ui(self):
        # 标题
        title_frame = ctk.CTkFrame(self, fg_color="transparent")
        title_frame.pack(fill="x", padx=20, pady=(15, 5))
        ctk.CTkLabel(title_frame, text="AutoSaveArtist",
                      font=("SimHei",18, "bold")).pack(side="left")
        ctk.CTkLabel(title_frame, text="自动保存助手",
                      font=("SimHei",11), text_color="#888").pack(side="left", padx=8)

        # 间隔设置 + 总开关
        intv_frame = ctk.CTkFrame(self, fg_color="#1e1e1e", corner_radius=10)
        intv_frame.pack(fill="x", padx=20, pady=(5, 10))
        ctk.CTkLabel(intv_frame, text="保存间隔",
                      font=("SimHei",13)).pack(side="left", padx=(15, 8))

        self.spinbox = SpinboxFrame(intv_frame,
                                     value=self.config.get("interval", 600) // 60,
                                     min_val=1, width=50,
                                     on_change=self._on_interval_change)
        self.spinbox.pack(side="left", padx=3)
        ctk.CTkLabel(intv_frame, text="分钟", font=("SimHei",12)).pack(side="left", padx=(2, 5))

        self.master_var = ctk.BooleanVar(value=self.config.get("master_enabled", True))
        self.master_switch = ctk.CTkSwitch(intv_frame, text="总开关", variable=self.master_var,
                                            font=("SimHei",11),
                                            command=self._toggle_master)
        self.master_switch.pack(side="right", padx=(0, 10))

        # 分隔
        ctk.CTkFrame(self, height=1, fg_color="#444").pack(fill="x", padx=20)

        # 列表头
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=20, pady=(10, 2))
        ctk.CTkLabel(hdr, text="软件", font=("SimHei",11, "bold"),
                      text_color="#aaa", width=70, anchor="w").pack(side="left", padx=(12, 2))
        ctk.CTkLabel(hdr, text="快捷键", font=("SimHei",11, "bold"),
                      text_color="#aaa", width=130).pack(side="left", padx=3)
        ctk.CTkLabel(hdr, text="开关", font=("SimHei",11, "bold"),
                      text_color="#aaa").pack(side="left", padx=8)
        ctk.CTkLabel(hdr, text="状态", font=("SimHei",11, "bold"),
                      text_color="#aaa", width=30).pack(side="left", padx=0)

        # 可滚动列表
        self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent", height=240)
        self.list_frame.pack(fill="both", expand=True, padx=15, pady=(0, 5))

        # 底部
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=20, pady=(5, 10))
        ctk.CTkButton(bottom, text="＋ 添加软件", width=120, height=32,
                       font=("SimHei",12),
                       fg_color="#2d5a27", hover_color="#3d7a37",
                       command=self._add_app).pack(side="left")
        self.startup_var = ctk.BooleanVar(value=self.config.get("startup", False))
        ctk.CTkSwitch(bottom, text="开机自启", variable=self.startup_var,
                       font=("SimHei", 11),
                       command=self._toggle_startup).pack(side="right", padx=10)

    def _refresh_app_list(self):
        for row in self.app_rows:
            row.destroy()
        self.app_rows.clear()
        for app in self.config.get("apps", []):
            row = AppRow(self.list_frame, app,
                          on_delete=self._delete_app,
                          on_change=self._auto_save)
            row.pack(fill="x", pady=3)
            self.app_rows.append(row)

    def _refresh_status(self):
        for row in self.app_rows:
            try:
                row.update_status()
            except Exception:
                pass
        self.after(3000, self._refresh_status)

    def _on_interval_change(self, minutes):
        self.config["interval"] = minutes * 60
        save_config(self.config)

    def _toggle_master(self):
        self.config["master_enabled"] = self.master_var.get()
        save_config(self.config)

    def _add_app(self):
        def on_add(data):
            if data:
                self.config.setdefault("apps", []).append(data)
                save_config(self.config)
                self._refresh_app_list()

        AddAppDialog(self, on_add)

    def _delete_app(self, row: AppRow):
        if row.app_data in self.config.get("apps", []):
            self.config["apps"].remove(row.app_data)
            save_config(self.config)
            self._refresh_app_list()

    def _toggle_startup(self):
        self.config["startup"] = self.startup_var.get()
        set_startup(self.config["startup"])
        save_config(self.config)

    def _auto_save(self):
        save_config(self.config)

    def _on_close(self):
        self.withdraw()

    def quit_app(self):
        if self.worker:
            self.worker.stop()
        save_config(self.config)
        self.destroy()


# ===================== 系统托盘 =====================

def create_tray_icon(main_window: MainWindow):
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([6, 4, 26, 28], fill="#4fc3f7", outline="#4fc3f7")
    draw.rectangle([16, 4, 26, 12], fill="#2b2b2b")
    draw.rectangle([11, 14, 21, 22], fill="#2b2b2b")
    draw.polygon([(18, 24), (24, 24), (16, 30), (8, 24), (14, 24)], fill="#fff")

    def on_show(icon, item):
        main_window.deiconify()
        main_window.lift()
        main_window.focus_force()

    def on_quit(icon, item):
        icon.stop()
        main_window.quit_app()
        os._exit(0)

    menu = pystray.Menu(
        pystray.MenuItem("显示主窗口", on_show, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出", on_quit),
    )
    return pystray.Icon(APP_NAME, img, "AutoSaveArtist", menu)


# ===================== 主入口 =====================

def main():
    mutex = win32event.CreateMutex(None, False, MUTEX_NAME)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        try:
            hwnd = win32gui.FindWindow(None, "AutoSaveArtist")
            if hwnd:
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        sys.exit(0)

    config = load_config()

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    main_window = MainWindow(config)
    tray_icon = create_tray_icon(main_window)

    tray_thread = threading.Thread(target=tray_icon.run, daemon=True)
    tray_thread.start()

    try:
        main_window.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        tray_icon.stop()


if __name__ == "__main__":
    main()
