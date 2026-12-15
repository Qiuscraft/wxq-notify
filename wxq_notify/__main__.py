import argparse
import tkinter as tk

from .app import Monitor
from .capture import enable_dpi_awareness
from .toast import notify


def main():
    parser = argparse.ArgumentParser(description="王者万象棋未读标记提醒")
    parser.add_argument("--test", action="store_true", help="仅发送一条测试通知")
    if parser.parse_args().test:
        notify(test=True)
        return
    enable_dpi_awareness()
    root = tk.Tk()
    Monitor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
