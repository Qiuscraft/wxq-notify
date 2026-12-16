"""Desktop controls and the single-threaded capture loop."""

import json
import os
import tkinter as tk
from pathlib import Path
from time import monotonic, strftime
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from .capture import Capture, game_window, user32
from .cards import CardTracker, find_cards
from .chat import FriendChat
from .detect import Sample, inspect_frame
from .latch import BadgeLatch
from .ocr import message_text
from .toast import APP_NAME, notify

CONFIG = Path(os.environ["LOCALAPPDATA"]) / "wxq-notify" / "sample.json"
INK = "#192831"
MUTED = "#64717a"
GREEN = "#007564"
AMBER = "#a65a0b"
BG = "#fafbfc"


def icon():
    image = Image.new("RGBA", (64, 64))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((2, 3, 61, 61), 14, fill=GREEN)
    pen.rounded_rectangle((13, 17, 50, 44), 7, fill="white")
    pen.polygon(((21, 41), (21, 51), (32, 41)), "white")
    for x in (22, 31, 40):
        pen.ellipse((x - 2, 29, x + 2, 33), GREEN)
    pen.ellipse((40, 6, 58, 24), "#ffc857", outline=GREEN, width=3)
    return ImageTk.PhotoImage(image)


def pick_sample(root, image):
    dialog = tk.Toplevel(root, background=BG)
    dialog.title("校准未读标记")
    dialog.transient(root)
    dialog.resizable(False, False)
    scale = min(
        1,
        root.winfo_screenwidth() * 0.82 / image.width,
        root.winfo_screenheight() * 0.70 / image.height,
    )
    width, height = round(image.width * scale), round(image.height * scale)
    shown = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS))
    view = tk.Canvas(
        dialog, width=width, height=height, highlightthickness=0, cursor="crosshair"
    )
    view.pack()
    view.create_image(0, 0, image=shown, anchor="nw")
    bar = tk.Frame(dialog, bg=BG)
    bar.pack(fill="x", padx=14, pady=10)
    chip = tk.Label(bar, bg="#dae1e6", width=3)
    chip.pack(side="left")
    note = tk.Label(bar, text="未读标记取色", fg=INK, bg=BG)
    note.pack(side="left", padx=10)
    result = point = None

    def choose(event):
        nonlocal point
        x = min(image.width - 1, max(0, int(event.x * image.width / width)))
        y = min(image.height - 1, max(0, int(event.y * image.height / height)))
        point = Sample.pick(image, x, y)
        color = "#{:02x}{:02x}{:02x}".format(*point.rgb)
        chip.config(bg=color)
        note.config(text=f"{x}, {y}    {color.upper()}")
        view.delete("target")
        for radius, outline in [(10, "black"), (9, "white")]:
            view.create_oval(
                event.x - radius,
                event.y - radius,
                event.x + radius,
                event.y + radius,
                outline=outline,
                tags="target",
            )
        valid = max(point.rgb) >= 130 and max(point.rgb) - min(point.rgb) >= 48
        if not valid:
            note.config(text="颜色过暗或接近灰色，请选彩色标记")
        save.config(state="normal" if valid else "disabled")

    def confirm():
        nonlocal result
        result = point
        dialog.destroy()

    save = ttk.Button(bar, text="保存校准", command=confirm, state="disabled")
    save.pack(side="right")
    ttk.Button(bar, text="取消", command=dialog.destroy).pack(side="right", padx=10)
    view.bind("<Button-1>", choose)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.grab_set()
    root.wait_window(dialog)
    return result


class Monitor:
    def __init__(self, root):
        self.root = root
        self.capture = Capture()
        self.latch = BadgeLatch()
        self.cards = CardTracker()
        self.preferences = CONFIG.with_name("preferences.json")
        try:
            prefs = json.loads(self.preferences.read_text(encoding="utf-8"))
            if not isinstance(prefs, dict):
                prefs = {}
        except (OSError, ValueError):
            prefs = {}
        self.details = tk.BooleanVar(root, value=prefs.get("details", True) is True)
        self.screen = tk.BooleanVar(root, value=prefs.get("screen") is True)
        self.chat = FriendChat()
        self.paused = self.calibrating = False
        self.latest = None
        self.photo = None
        self.sent = 0
        try:
            self.sample = Sample.load(CONFIG)
        except (ValueError, KeyError, OSError, TypeError):
            self.sample = None
        root.title(APP_NAME)
        root.configure(bg=BG)
        root.resizable(False, False)
        root.iconphoto(True, icon())
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.option_add("*Font", ("Microsoft YaHei UI", 10))
        ttk.Style().configure(
            "TButton", font=("Microsoft YaHei UI", 10), padding=(7, 5)
        )
        self.scale = root.winfo_fpixels("1i") / 96
        self.width = round(432 * self.scale)
        self.height = round(self.width * 0.375)
        body = tk.Frame(root, bg=BG)
        body.pack(padx=round(21 * self.scale), pady=round(18 * self.scale))
        header = tk.Frame(body, bg=BG)
        header.pack(fill="x")
        tk.Label(
            header,
            text="聊天提醒",
            bg=BG,
            fg=INK,
            font=("Microsoft YaHei UI", 15, "bold"),
        ).pack(side="left")
        self.toggle = ttk.Button(header, text="暂停监测", command=self.pause)
        self.toggle.pack(side="right")
        self.status = tk.Label(body, text="正在连接游戏", bg=BG, fg=MUTED, anchor="w")
        self.status.pack(fill="x", pady=(10, 12))
        self.visual = tk.Frame(body, bg=BG)
        self.preview = tk.Canvas(
            self.visual,
            width=self.width,
            height=self.height,
            highlightthickness=0,
            bg="#e9eef1",
        )
        self.preview.pack()
        self.blank("等待画面")
        controls = tk.Frame(self.visual, bg=BG)
        controls.pack(fill="x", pady=(13, 16))
        self.mode = tk.Label(controls, bg=BG, fg=INK)
        self.mode.pack(side="left")
        self.pick = ttk.Button(
            controls, text="校准标记", command=self.calibrate, state="disabled"
        )
        self.pick.pack(side="right")
        self.reset = ttk.Button(
            controls, text="恢复默认", command=lambda: self.configure(None)
        )
        self.reset.pack(side="right", padx=8)
        self.show_mode()
        self.options = options = tk.Frame(body, bg=BG)
        options.pack(fill="x", pady=(0, 14))
        for label, var, side in [
            ("通知显示消息内容", self.details, "left"),
            ("备用画面识别", self.screen, "right"),
        ]:
            tk.Checkbutton(
                options,
                text=label,
                variable=var,
                fg=INK,
                bg=BG,
                activebackground=BG,
                command=self.change_mode if var is self.screen else self.save_options,
            ).pack(side=side)
        ttk.Separator(body).pack(fill="x")
        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x", pady=(14, 0))
        self.history = tk.Label(footer, text="本次提醒  0", fg=MUTED, bg=BG)
        self.history.pack(side="left")
        ttk.Button(footer, text="测试通知", command=lambda: self.send(test=True)).pack(
            side="right"
        )
        self.show_source()
        self.timer = self.root.after(50, self.poll)

    def show_source(self):
        if self.screen.get():
            self.visual.pack(before=self.options)
        else:
            self.visual.pack_forget()
        if not self.paused:
            self.status.config(
                text="正在连接游戏" if self.screen.get() else "正在检查好友私聊"
            )

    def change_mode(self):
        self.capture.close()
        self.blank("等待画面")
        self.pick.config(state="disabled")
        self.latch = BadgeLatch()
        self.cards = CardTracker()
        self.chat = FriendChat()
        self.show_source()
        self.save_options()

    def save_options(self):
        prefs = {"details": self.details.get(), "screen": self.screen.get()}
        try:
            self.preferences.parent.mkdir(parents=True, exist_ok=True)
            self.preferences.write_text(json.dumps(prefs), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("无法保存设置", str(exc), parent=self.root)

    def show_mode(self):
        self.mode.config(text="自定义取色" if self.sample else "大厅自动识别")
        self.reset.config(state="normal" if self.sample else "disabled")

    def configure(self, sample):
        try:
            if sample:
                sample.save(CONFIG)
            else:
                CONFIG.unlink(missing_ok=True)
        except OSError as exc:
            messagebox.showerror("无法保存设置", str(exc), parent=self.root)
            return
        self.sample = sample
        self.latch = BadgeLatch()
        self.show_mode()

    def calibrate(self):
        if self.latest is None:
            return
        self.calibrating = True
        self.capture.close()
        try:
            selected = pick_sample(self.root, self.latest)
            if selected:
                self.configure(selected)
        finally:
            self.calibrating = False

    def blank(self, text):
        self.latest = self.photo = None
        self.preview.delete("all")
        self.preview.create_text(
            self.width / 2,
            self.height / 2,
            text=text,
            fill=MUTED,
            font=("Microsoft YaHei UI", 11),
        )

    def pause(self):
        self.paused = not self.paused
        self.toggle.config(text="恢复监测" if self.paused else "暂停监测")
        if self.paused:
            self.capture.close()
            self.unavailable("已暂停")
        else:
            self.chat = FriendChat()
            self.status.config(text="正在连接游戏")

    def unavailable(self, reason):
        self.latch.update(None, foreground=False, now=monotonic())
        self.status.config(text=reason, fg=MUTED)
        self.pick.config(state="disabled")
        self.blank("监测已暂停" if self.paused else "等待游戏画面")

    def send(self, *, test=False, message=""):
        try:
            notify(test=test, message=message)
        except RuntimeError as exc:
            self.history.config(text="通知失败，检查系统设置", fg=AMBER)
            if test:
                messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            return
        if not test:
            self.sent += 1
        event = "测试已发送" if test else f"本次提醒  {self.sent}"
        self.history.config(text=f"{event}    {strftime('%H:%M:%S')}", fg=MUTED)

    def display(self, image):
        self.latest = image
        self.pick.config(state="normal")
        reading = inspect_frame(image, self.sample)
        foreground = self.capture.foreground
        now = monotonic()
        boxes = find_cards(image)
        fresh = self.cards.new_cards([image.crop(box) for box in boxes], now)
        if self.latch.update(
            reading.visible,
            foreground=foreground,
            now=now,
            digits=reading.digits,
            new_card=bool(fresh),
        ):
            texts = [message_text(card) for card in fresh] if self.details.get() else []
            self.send(message="\n".join(filter(None, texts)))
        where = "游戏前台 · 静默" if foreground else "后台监测中"
        if boxes:
            self.status.config(text=f"{where}    /    消息卡片  {len(boxes)}", fg=AMBER)
        elif reading.visible is None:
            self.status.config(
                text="等待大厅聊天入口" if not self.sample else "等待标记区域可见",
                fg=MUTED,
            )
        else:
            what = "检测到未读标记" if reading.visible else "无未读标记"
            self.status.config(
                text=f"{where}    /    {what}", fg=AMBER if reading.visible else GREEN
            )
        if self.root.state() != "normal":
            return
        crop = image.crop(reading.preview)
        tile = crop.resize((self.width, self.height), Image.Resampling.BILINEAR)
        pen = ImageDraw.Draw(tile)
        for box in reading.targets:
            rect = tuple(
                (v - reading.preview[i % 2])
                * (self.width / crop.width if i % 2 == 0 else self.height / crop.height)
                for i, v in enumerate(box)
            )
            pen.rectangle(
                rect, outline="#ffe08b" if reading.visible else "#66f5d7", width=2
            )
        self.photo = ImageTk.PhotoImage(tile)
        self.preview.delete("all")
        self.preview.create_image(0, 0, image=self.photo, anchor="nw")

    def check_chat(self):
        hwnd = game_window()
        foreground = bool(hwnd and user32.GetForegroundWindow() == hwnd)
        messages = self.chat.poll(details=self.details.get() and not foreground)
        if messages and not foreground:
            self.send(message="\n".join(messages[-3:]).strip())
        if self.chat.retrying:
            self.status.config(text="好友私聊  /  缓存读取重试中", fg=AMBER)
        elif not hwnd:
            self.status.config(text="好友私聊  /  等待游戏启动", fg=MUTED)
        elif not self.chat.ready:
            self.status.config(text="好友私聊  /  等待本地聊天缓存", fg=MUTED)
        else:
            state = "游戏前台 · 静默" if foreground else "后台监测中"
            if user32.IsIconic(hwnd):
                state = "游戏已最小化 · 监测中"
            self.status.config(text=f"好友私聊  /  {state}", fg=GREEN)

    def poll(self):
        delay = 520
        try:
            if not self.paused and not self.calibrating:
                if not self.screen.get():
                    self.check_chat()
                    return
                image = self.capture.read()
                if image is not None:
                    if not image.getbbox():
                        self.unavailable("黑屏，等待画面恢复")
                    else:
                        self.display(image)
        except (OSError, RuntimeError) as exc:
            self.capture.close()
            reason = (
                str(exc)
                if not getattr(exc, "winerror", None)
                else f"窗口捕获失败 ({exc.winerror})"
            )
            self.unavailable(
                reason[:24] if self.screen.get() else "好友私聊缓存不可用，重试中"
            )
            delay = 1800
        finally:
            self.timer = self.root.after(delay, self.poll)

    def close(self):
        self.root.after_cancel(self.timer)
        self.capture.close()
        self.root.destroy()
