from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import shutil
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from . import __version__, nvdata, vendor
from .adb import Adb
from .common import OperationError, Runner
from .ext4 import Ext4Vendor
from .mtk import MtkClient


class App(ttk.Frame):
    def __init__(self, window: tk.Tk):
        super().__init__(window, padding=12)
        self.window, self.events = window, queue.Queue()
        self.busy = False
        self.actions = []
        self.vars = {}
        state = Path(os.environ.get("GAQ_OPEN_STATE_DIR", Path(os.environ.get("LOCALAPPDATA", Path.home())) / "GAQ-VoLTE-Open"))
        self.settings_file = state / "settings.json"
        try:
            saved = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        for name, default in {"adb": shutil.which("adb") or "adb", "mtk_python": "", "mtk_script": "", "debugfs": "", "e2fsck": "", "serial": "",
                              "family": "generic", "vendor_input": "", "vendor_output": "", "vendor_mode": "folder", "mcc": "452", "mnc": "04", "protocol": "IP",
                              "nv_input": "", "nv_output": "", "nv_profile": "", "partition": "vendor", "flash_image": "", "sessions": str(Path.home() / "GAQ-Backups")}.items():
            self.vars[name] = tk.StringVar(value=saved.get(name, default) if name in {"adb", "mtk_python", "mtk_script", "debugfs", "e2fsck", "sessions"} else default)
        self.stock = tk.BooleanVar(value=True)
        self.create_apn = tk.BooleanVar(value=False)
        self.pack(fill="both", expand=True)
        ttk.Label(self, text="GAQ VoLTE Open", font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(self, text=f"v{__version__} alpha · Mã nguồn mở · Cấu hình Android / Vendor / NVDATA / MTK", wraplength=1000).pack(anchor="w", pady=(0, 8))
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.adb_tab()
        self.vendor_tab()
        self.nvdata_tab()
        self.mtk_tab()
        self.settings_tab()
        logframe = ttk.LabelFrame(self, text="Nhật ký", padding=5)
        logframe.pack(fill="both", pady=(8, 0))
        self.logbox = tk.Text(logframe, height=5, wrap="word", state="disabled", font=("Consolas", 10))
        scroll = ttk.Scrollbar(logframe, command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.logbox.pack(fill="both", expand=True)
        self.progress = ttk.Progressbar(self, mode="indeterminate")
        self.progress.pack(fill="x", pady=(5, 0))
        self.status = tk.StringVar(value="Sẵn sàng. Chưa có tác vụ nào được thực thi.")
        ttk.Label(self, textvariable=self.status, wraplength=1000).pack(fill="x")
        self.runner = Runner(self.log)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self.drain)

    def tab(self, name):
        page = ttk.Frame(self.tabs)
        canvas = tk.Canvas(page, highlightthickness=0, background="#eeeeee")
        vertical = ttk.Scrollbar(page, orient="vertical", command=canvas.yview)
        horizontal = ttk.Scrollbar(page, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        page.rowconfigure(0, weight=1)
        page.columnconfigure(0, weight=1)
        canvas.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        frame = ttk.Frame(canvas, padding=10)
        item = canvas.create_window(0, 0, window=frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=max(760, e.width)))
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        frame.columnconfigure(1, weight=1)
        self.tabs.add(page, text=name)
        return frame

    def row(self, frame, row, label, name, browse=None):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(frame, textvariable=self.vars[name]).grid(row=row, column=1, sticky="ew", pady=5)
        if browse:
            ttk.Button(frame, text="Chọn…", command=browse).grid(row=row, column=2, padx=(6, 0))

    def file(self, name, save=False, folder=False):
        value = filedialog.askdirectory() if folder else (filedialog.asksaveasfilename() if save else filedialog.askopenfilename())
        if value:
            self.vars[name].set(value)

    def button(self, parent, text, command):
        b = ttk.Button(parent, text=text, command=command)
        b.pack(side="left", padx=(0, 6), pady=6)
        self.actions.append(b)
        return b

    def buttons(self, frame, row):
        bar = ttk.Frame(frame)
        bar.grid(row=row, column=0, columnspan=3, sticky="w")
        return bar

    def note(self, frame, row, text):
        label = ttk.Label(frame, text=text, wraplength=880, foreground="#34495e")
        label.grid(row=row, column=0, columnspan=3, sticky="ew", pady=7)
        frame.bind("<Configure>", lambda e: label.configure(wraplength=max(400, e.width-30)), add="+")

    def adb_tab(self):
        frame = self.tab("ADB / IMS")
        ttk.Label(frame, text="Thiết bị").grid(row=0, column=0, sticky="w")
        self.devicebox = ttk.Combobox(frame, textvariable=self.vars["serial"], state="readonly")
        self.devicebox.grid(row=0, column=1, sticky="ew")
        bar = self.buttons(frame, 1)
        self.button(bar, "Quét thiết bị", self.scan)
        self.button(bar, "Đọc thông tin / IMS", self.info)
        self.button(bar, "Mở APN trên máy", self.open_apn)
        ttk.Label(frame, text="Nhóm cấu hình").grid(row=2, column=0, sticky="w")
        ttk.Combobox(frame, textvariable=self.vars["family"], values=("generic", "mtk", "samsung", "vivo"), state="readonly").grid(row=2, column=1, sticky="w")
        self.button(self.buttons(frame, 3), "Ghi cờ VoLTE cơ bản", self.basic)
        self.note(frame, 4, "Tool đọc lại cờ sau khi ghi. Kết quả đó chưa chứng minh đăng ký IMS, cuộc gọi VoLTE hoặc giữ cấu hình sau reboot. Bản alpha không chép khóa ADB dùng chung và không tự cài helper của tool cũ.")

    def vendor_tab(self):
        frame = self.tab("Build Vendor")
        ttk.Label(frame, text="Định dạng").grid(row=0, column=0, sticky="w")
        ttk.Combobox(frame, textvariable=self.vars["vendor_mode"], values=("folder", "raw-ext4"), state="readonly").grid(row=0, column=1, sticky="w")
        self.row(frame, 1, "Vendor gốc", "vendor_input", lambda: self.file("vendor_input", folder=self.vars["vendor_mode"].get()=="folder"))
        self.row(frame, 2, "Đầu ra mới", "vendor_output", lambda: self.file("vendor_output", save=True))
        net = ttk.Frame(frame)
        net.grid(row=3, column=0, columnspan=3, sticky="w")
        for label, key, width in (("MCC", "mcc", 6), ("MNC", "mnc", 6)):
            ttk.Label(net, text=label).pack(side="left", padx=(0, 5))
            ttk.Entry(net, textvariable=self.vars[key], width=width).pack(side="left", padx=(0, 12))
        ttk.Combobox(net, textvariable=self.vars["protocol"], values=("IP", "IPV4V6", "IPV6"), state="readonly", width=10).pack(side="left")
        ttk.Checkbutton(frame, text="Cho tạo apns-conf.xml nếu thiếu (chỉ chế độ folder)", variable=self.create_apn).grid(row=4, column=0, columnspan=3, sticky="w", pady=6)
        self.button(self.buttons(frame, 5), "Build bản sao Vendor", self.build_vendor)
        self.note(frame, 6, "Folder: sửa build.prop và APN, giữ bản gốc; cần giữ fs_config/file_contexts của ROM kitchen khi đóng image. RAW EXT4: cần debugfs/e2fsck, có sao chép image, giữ uid/gid/mode/xattr, kiểm tra filesystem và đọc lại. Chưa hỗ trợ Super, EROFS hoặc sparse trực tiếp.")

    def nvdata_tab(self):
        frame = self.tab("NVDATA theo profile")
        for row, label, key, save in ((0, "NVDATA gốc", "nv_input", False), (1, "Profile JSON", "nv_profile", False), (2, "Image đầu ra mới", "nv_output", True)):
            self.row(frame, row, label, key, lambda k=key, s=save: self.file(k, save=s))
        bar = self.buttons(frame, 3)
        self.button(bar, "Phân tích SHA-256", self.inspect_nv)
        self.button(bar, "Vá theo profile đã đối chiếu", self.patch_nv)
        self.note(frame, 4, "Chỉ vá khi SHA-256, kích thước và byte gốc khớp profile. Không có công thức NVDATA chung cho mọi modem. Repository chỉ kèm profile tổng hợp để test, không kèm profile điện thoại đã kiểm chứng. Bản gốc luôn được giữ; đầu ra có biên bản hash.")

    def mtk_tab(self):
        frame = self.tab("MTK / Flash")
        self.row(frame, 0, "Phân vùng", "partition")
        self.row(frame, 1, "RAW image cần nạp", "flash_image", lambda: self.file("flash_image"))
        self.row(frame, 2, "Thư mục backup", "sessions", lambda: self.file("sessions", folder=True))
        ttk.Checkbutton(frame, text="MTKClient --stock (giữ cơ chế xác thực gốc của thiết bị)", variable=self.stock).grid(row=3, column=0, columnspan=3, sticky="w")
        bar = self.buttons(frame, 4)
        self.button(bar, "Đọc GPT", self.gpt)
        self.button(bar, "Dump phân vùng", self.dump)
        self.button(bar, "Backup NVRAM + NVDATA", self.backup_modem)
        self.button(bar, "Nạp + đọc lại xác minh", self.flash)
        self.note(frame, 5, "Dùng MTKClient nguồn mở cài riêng. Mỗi lần nạp sẽ dump bản gốc trước, kiểm tra kích thước, ghi và đọc lại SHA-256. Bản alpha chỉ nhận RAW đầy đủ đúng bằng kích thước phân vùng. Can thiệp firmware có thể làm máy không boot; giữ backup đúng thiết bị. Không tự mở khóa bootloader, xóa FRP hoặc format userdata.")

    def settings_tab(self):
        frame = self.tab("Công cụ / Thiết lập")
        for row, label, key in ((0, "ADB executable", "adb"), (1, "Python của MTKClient", "mtk_python"), (2, "MTKClient mtk.py", "mtk_script"), (3, "debugfs executable", "debugfs"), (4, "e2fsck executable", "e2fsck")):
            self.row(frame, row, label, key, lambda k=key: self.file(k))
        self.button(self.buttons(frame, 5), "Lưu đường dẫn", self.save)
        self.note(frame, 6, "Không kèm engine .pyd của tool gốc, khóa quản trị, token hoặc khóa ADB. Cài backend và driver theo tài liệu upstream. Giao diện này không tự tải hay cài driver Windows.")

    def log(self, message):
        self.events.put(("log", str(message)))

    def perform(self, action, done=None):
        if self.busy:
            return
        self.busy = True
        self.status.set("Đang xử lý…")
        for b in self.actions:
            b.configure(state="disabled")
        self.progress.start(12)
        def work():
            try:
                result = action()
                self.events.put(("result", (result, done)))
            except Exception as exc:
                self.events.put(("error", str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def drain(self):
        try:
            for _ in range(100):
                kind, data = self.events.get_nowait()
                if kind == "log":
                    self.logbox.configure(state="normal")
                    self.logbox.insert("end", data + "\n")
                    if int(self.logbox.index("end-1c").split(".")[0]) > 3000:
                        self.logbox.delete("1.0", "1000.0")
                    self.logbox.see("end")
                    self.logbox.configure(state="disabled")
                else:
                    self.busy = False
                    self.progress.stop()
                    for b in self.actions:
                        b.configure(state="normal")
                    if kind == "error":
                        self.status.set("Chưa hoàn tất: " + data)
                        self.log("LỖI: " + data)
                        messagebox.showerror("Chưa hoàn tất", data, parent=self.window)
                    else:
                        result, done = data
                        self.status.set("Đã xử lý. Xem kết quả và giới hạn xác minh trong nhật ký.")
                        if done:
                            done(result)
                        self.log(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        except queue.Empty:
            pass
        self.after(100, self.drain)

    def adb(self):
        return Adb(self.vars["adb"].get(), self.runner)

    def scan(self):
        backend = self.adb()
        def done(devices):
            ready = [d.serial for d in devices if d.state == "device"]
            self.devicebox.configure(values=ready)
            self.vars["serial"].set(ready[0] if ready else "")
        self.perform(backend.devices, done)

    def info(self):
        adb, serial = self.adb(), self.vars["serial"].get()
        self.perform(lambda: adb.info(serial))

    def basic(self):
        if not messagebox.askyesno("Ghi cấu hình", "Ghi và đọc lại cờ VoLTE trên máy đã chọn? Đây chưa phải xác nhận cuộc gọi IMS.", parent=self.window):
            return
        adb, serial, family = self.adb(), self.vars["serial"].get(), self.vars["family"].get()
        self.perform(lambda: adb.configure_basic(serial, family))

    def open_apn(self):
        adb, serial = self.adb(), self.vars["serial"].get()
        self.perform(lambda: adb.open_apn(serial))

    def build_vendor(self):
        values = {k: self.vars[k].get() for k in ("vendor_input", "vendor_output", "vendor_mode", "mcc", "mnc", "protocol", "debugfs", "e2fsck")}
        if not values["vendor_input"].strip() or not values["vendor_output"].strip():
            messagebox.showerror("Thiếu đường dẫn", "Chọn Vendor gốc và đầu ra mới trước khi build.", parent=self.window)
            return
        create = self.create_apn.get()
        def action():
            args = (Path(values["vendor_input"]), Path(values["vendor_output"]), values["mcc"], values["mnc"], values["protocol"])
            if values["vendor_mode"] == "folder":
                return vendor.prepare_folder(*args, create_apn=create)
            return Ext4Vendor(values["debugfs"], values["e2fsck"], self.runner).prepare(*args)
        self.perform(action)

    def inspect_nv(self):
        path = Path(self.vars["nv_input"].get())
        self.perform(lambda: nvdata.inspect(path))

    def patch_nv(self):
        paths = [Path(self.vars[k].get()) for k in ("nv_input", "nv_output", "nv_profile")]
        self.perform(lambda: nvdata.patch(*paths))

    def mtk(self):
        return MtkClient(self.vars["mtk_python"].get(), Path(self.vars["mtk_script"].get()), self.runner, stock=self.stock.get())

    def gpt(self):
        try:
            backend = self.mtk()
        except OperationError as exc:
            messagebox.showerror("Thiếu backend", str(exc), parent=self.window)
            return
        self.perform(backend.gpt)

    def dump(self):
        target = filedialog.asksaveasfilename(defaultextension=".img", parent=self.window)
        if target:
            try:
                backend, partition = self.mtk(), self.vars["partition"].get()
            except OperationError as exc:
                messagebox.showerror("Thiếu backend", str(exc), parent=self.window)
                return
            self.perform(lambda: backend.read(partition, Path(target)))

    def backup_modem(self):
        try:
            backend = self.mtk()
        except OperationError as exc:
            messagebox.showerror("Thiếu backend", str(exc), parent=self.window)
            return
        directory = Path(self.vars["sessions"].get()) / ("modem-" + time.strftime("%Y%m%d-%H%M%S"))
        self.perform(lambda: {name: backend.read(name, directory / (name + ".img")) for name in ("nvram", "nvdata")})

    def flash(self):
        partition = self.vars["partition"].get()
        confirmation = simpledialog.askstring("Xác nhận nạp", f"Chỉ tiếp tục trên thiết bị anh có quyền sửa. Gõ tên phân vùng '{partition}' để backup → nạp → đọc lại:", parent=self.window)
        if confirmation is None:
            return
        try:
            backend = self.mtk()
        except OperationError as exc:
            messagebox.showerror("Thiếu backend", str(exc), parent=self.window)
            return
        image, sessions = Path(self.vars["flash_image"].get()), Path(self.vars["sessions"].get())
        self.perform(lambda: backend.flash_verified(partition, image, sessions, confirmation))

    def save(self):
        names = ("adb", "mtk_python", "mtk_script", "debugfs", "e2fsck", "sessions")
        self.settings_file.parent.mkdir(parents=True, exist_ok=True)
        self.settings_file.write_text(json.dumps({k: self.vars[k].get() for k in names}, indent=2), encoding="utf-8")
        self.status.set("Đã lưu đường dẫn công cụ.")

    def close(self):
        if self.busy:
            messagebox.showwarning("Đang xử lý", "Hãy chờ tác vụ hoàn tất. Không đóng giữa lúc ghi firmware.", parent=self.window)
            return
        self.window.destroy()


def main():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    window = tk.Tk()
    window.title("GAQ VoLTE Open v" + __version__ + " alpha")
    width, height = min(1050, window.winfo_screenwidth()-40), min(740, window.winfo_screenheight()-90)
    window.geometry(f"{width}x{height}")
    window.minsize(min(850, width), min(570, height))
    ttk.Style(window).theme_use("clam")
    App(window)
    window.mainloop()
