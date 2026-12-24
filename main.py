import json
import os
import re
import csv
import time
import threading
from datetime import datetime
from tkinter import messagebox, filedialog
import customtkinter as ctk
import requests

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

TIMEOUT = 5

BG_MAIN = "#f3e8ff"
BG_CARD = "#ffffff"
BG_INPUT = "#faf5ff"
BG_ROW = "#f8f5ff"
BG_ROW_SEL = "#e9d5ff"
BG_HEADER = "#d8b4fe"
ACCENT = "#8b5cf6"
ACCENT_HOVER = "#7c3aed"
ACCENT_LIGHT = "#a78bfa"
DANGER = "#9333ea"
DANGER_HOVER = "#7e22ce"
MUTED_BTN = "#c4b5fd"
MUTED_BTN_HOVER = "#a78bfa"
TEXT_DARK = "#2e1065"
TEXT_MUTED = "#7e22ce"
OK_COLOR = "#15803d"
FAIL_COLOR = "#b91c1c"


def resolve_data_file(filename: str) -> str:
    """Возвращает путь, куда реально можно писать."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    local_path = os.path.join(script_dir, filename)
    try:
        if os.path.isdir(local_path):
            raise PermissionError("Это папка, а не файл")
        with open(local_path, "a", encoding="utf-8"):
            pass
        return local_path
    except Exception:
        appdata = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        fallback_dir = os.path.join(appdata, "SiteMonitor")
        os.makedirs(fallback_dir, exist_ok=True)
        return os.path.join(fallback_dir, filename)


DATA_FILE = resolve_data_file("sites.json")
HISTORY_FILE = resolve_data_file("history.json")


class SiteMonitorApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Мониторинг доступности сайтов")
        self.geometry("1150x740")
        self.minsize(950, 620)
        self.configure(fg_color=BG_MAIN)

        self.sites = self.load_json(DATA_FILE, [])
        self.history = self.load_json(HISTORY_FILE, [])
        self.results = {}
        self.auto_running = False
        self.selected_url = None
        self.row_widgets = {}

        self.build_ui()
        self.rebuild_rows()
        self.log(f"Файл данных: {DATA_FILE}")

    def build_ui(self):
        top = ctk.CTkFrame(self, corner_radius=14, fg_color=BG_CARD)
        top.pack(fill="x", padx=16, pady=(16, 8))

        self.url_entry = ctk.CTkEntry(
            top,
            placeholder_text="Введите URL, например https://example.com",
            height=42, corner_radius=10,
            fg_color=BG_INPUT, border_color=ACCENT_LIGHT, text_color=TEXT_DARK,
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(14, 10), pady=14)
        self.url_entry.bind("<Return>", lambda e: self.add_site())

        ctk.CTkButton(top, text="Добавить", width=115, height=42, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="white",
                      font=("Segoe UI", 12, "bold"),
                      command=self.add_site).pack(side="left", padx=4, pady=14)

        ctk.CTkButton(top, text="Удалить", width=110, height=42, corner_radius=10,
                      fg_color=DANGER, hover_color=DANGER_HOVER, text_color="white",
                      font=("Segoe UI", 12, "bold"),
                      command=self.delete_selected).pack(side="left", padx=4, pady=14)

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x", padx=16, pady=(0, 8))

        ctk.CTkButton(actions, text="Проверить все", height=38, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="white",
                      command=self.check_all).pack(side="left", padx=(0, 8))

        ctk.CTkButton(actions, text="Проверить выбранный", height=38, corner_radius=10,
                      fg_color=ACCENT_LIGHT, hover_color=ACCENT, text_color="white",
                      command=self.check_selected).pack(side="left", padx=(0, 8))

        self.auto_btn = ctk.CTkButton(actions, text="Авто-проверка", height=38, corner_radius=10,
                                      fg_color=DANGER, hover_color=DANGER_HOVER, text_color="white",
                                      command=self.toggle_auto)
        self.auto_btn.pack(side="left", padx=(0, 8))

        self.interval_var = ctk.StringVar(value="30")
        ctk.CTkOptionMenu(actions, values=["10", "30", "60", "120"],
                          variable=self.interval_var, width=80, height=38,
                          fg_color=BG_INPUT, button_color=ACCENT_LIGHT,
                          button_hover_color=ACCENT,
                          text_color=TEXT_DARK, dropdown_fg_color=BG_CARD,
                          dropdown_text_color=TEXT_DARK).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(actions, text="сек", text_color=TEXT_MUTED).pack(side="left", padx=(0, 16))

        ctk.CTkButton(actions, text="Экспорт CSV", height=38, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="white",
                      command=self.export_csv).pack(side="left", padx=(0, 8))

        ctk.CTkButton(actions, text="Очистить всё", height=38, corner_radius=10,
                      fg_color=MUTED_BTN, hover_color=MUTED_BTN_HOVER, text_color=TEXT_DARK,
                      command=self.clear_all).pack(side="left", padx=(0, 8))

        self.status_label = ctk.CTkLabel(actions, text="Готово", text_color=TEXT_MUTED)
        self.status_label.pack(side="right")

        self.counter_label = ctk.CTkLabel(self, text="", font=("Segoe UI", 14, "bold"),
                                          text_color=TEXT_DARK)
        self.counter_label.pack(anchor="w", padx=18, pady=(0, 4))

        self.search_entry = ctk.CTkEntry(self, placeholder_text="Поиск по списку...",
                                         height=36, corner_radius=10, fg_color="white",
                                         border_color="#d8b4fe", text_color=TEXT_DARK)
        self.search_entry.pack(fill="x", padx=16, pady=(0, 8))
        self.search_entry.bind("<KeyRelease>", lambda e: self.filter_rows())

        table_frame = ctk.CTkFrame(self, corner_radius=14, fg_color=BG_CARD)
        table_frame.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        header = ctk.CTkFrame(table_frame, fg_color=BG_HEADER, corner_radius=10)
        header.pack(fill="x", padx=8, pady=(8, 4))
        for text, width in [("URL", 440), ("Статус", 120), ("HTTP-код", 90),
                            ("Время (мс)", 100), ("Последняя проверка", 170)]:
            ctk.CTkLabel(header, text=text, width=width, font=("Segoe UI", 11, "bold"),
                         text_color=TEXT_DARK).pack(side="left", padx=4, pady=6)

        self.rows_container = ctk.CTkScrollableFrame(table_frame, fg_color="#faf5ff")
        self.rows_container.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        log_frame = ctk.CTkFrame(self, corner_radius=14, fg_color=BG_CARD)
        log_frame.pack(fill="x", padx=16, pady=(0, 16))
        self.log_box = ctk.CTkTextbox(log_frame, height=90, fg_color=BG_INPUT,
                                      text_color=TEXT_DARK, border_width=0)
        self.log_box.pack(fill="x", padx=8, pady=8)
        self.log("Приложение запущено")

    def log(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_box.insert("end", f"[{ts}] {msg}\n")
        self.log_box.see("end")

    def load_json(self, path, default):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data if isinstance(data, list) else default
            except Exception:
                return default
        return default

    def save_sites(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(self.sites, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.log(f"Не удалось сохранить sites.json: {e}")

    def save_history(self):
        try:
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self.history[-200:], f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.log(f"Не удалось сохранить history.json: {e}")

    @staticmethod
    def is_valid_url(url: str) -> bool:
        if not url or any(ch.isspace() for ch in url):
            return False
        return bool(re.match(r"^https?://", url))

    def rebuild_rows(self):
        for w in self.rows_container.winfo_children():
            w.destroy()
        self.row_widgets = {}

        for url in self.sites:
            res = self.results.get(url, {})
            row = ctk.CTkFrame(self.rows_container, fg_color=BG_ROW, corner_radius=8)
            row.pack(fill="x", padx=4, pady=3)

            lbl_url = ctk.CTkLabel(row, text=url, width=440, anchor="w", text_color=TEXT_DARK)
            lbl_url.pack(side="left", padx=4, pady=6)

            status = res.get("status", "—")
            color = OK_COLOR if status == "Доступен" else (FAIL_COLOR if status not in ("—", "") else TEXT_MUTED)
            lbl_status = ctk.CTkLabel(row, text=status, width=120, text_color=color)
            lbl_status.pack(side="left", padx=4)

            lbl_code = ctk.CTkLabel(row, text=str(res.get("code", "—")), width=90, text_color=TEXT_DARK)
            lbl_code.pack(side="left", padx=4)

            lbl_time = ctk.CTkLabel(row, text=str(res.get("time", "—")), width=100, text_color=TEXT_DARK)
            lbl_time.pack(side="left", padx=4)

            lbl_last = ctk.CTkLabel(row, text=str(res.get("last_check", "—")), width=170, text_color=TEXT_MUTED)
            lbl_last.pack(side="left", padx=4)

            for widget in (row, lbl_url, lbl_status):
                widget.bind("<Button-1>", lambda e, u=url: self.select_url(u))

            self.row_widgets[url] = {
                "row": row,
                "status": lbl_status,
                "code": lbl_code,
                "time": lbl_time,
                "last": lbl_last,
            }

        self.filter_rows()
        self.update_counters()

    def filter_rows(self):
        query = self.search_entry.get().strip().lower() if hasattr(self, "search_entry") else ""
        for url, data in self.row_widgets.items():
            if query and query not in url.lower():
                data["row"].pack_forget()
            else:
                data["row"].pack(fill="x", padx=4, pady=3)

    def select_url(self, url):
        self.selected_url = url
        for u, data in self.row_widgets.items():
            data["row"].configure(fg_color=BG_ROW_SEL if u == url else BG_ROW)

    def update_counters(self):
        total = len(self.sites)
        ok = sum(1 for v in self.results.values() if v.get("status") == "Доступен")
        fail = sum(1 for v in self.results.values() if v.get("status") not in (None, "", "Доступен"))
        self.counter_label.configure(
            text=f"Всего: {total}   |   Доступно: {ok}   |   Недоступно/Ошибки: {fail}"
        )

    def add_site(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showerror("Ошибка", "Поле URL не может быть пустым")
            return
        if not self.is_valid_url(url):
            messagebox.showerror("Ошибка", "Некорректный URL (нужен http:// или https://)")
            return
        if url in self.sites:
            messagebox.showwarning("Дубликат", "Этот сайт уже в списке")
            return

        # Сначала обновляем интерфейс, потом пробуем сохранить
        self.sites.append(url)
        self.url_entry.delete(0, "end")
        self.rebuild_rows()
        self.save_sites()
        self.log(f"Добавлен сайт: {url}")

    def delete_selected(self):
        if not self.selected_url:
            messagebox.showinfo("Удаление", "Кликните по строке, чтобы выбрать сайт")
            return
        url = self.selected_url
        if url in self.sites:
            self.sites.remove(url)
            self.results.pop(url, None)
            self.selected_url = None
            self.rebuild_rows()
            self.save_sites()
            self.log(f"Удалён сайт: {url}")

    def clear_all(self):
        if not self.sites:
            messagebox.showinfo("Очистка", "Список уже пуст")
            return
        if messagebox.askyesno("Очистить всё", "Удалить все сайты?"):
            self.sites.clear()
            self.results.clear()
            self.selected_url = None
            self.rebuild_rows()
            self.save_sites()
            self.log("Список очищен")

    def check_one(self, url):
        start = time.time()
        try:
            r = requests.get(url, timeout=TIMEOUT)
            elapsed = int((time.time() - start) * 1000)
            status = "Доступен" if r.status_code == 200 else "Недоступен"
            result = {"status": status, "code": r.status_code, "time": elapsed}
        except requests.exceptions.Timeout:
            result = {"status": "Таймаут", "code": "—", "time": "—"}
        except requests.exceptions.RequestException:
            result = {"status": "Ошибка", "code": "—", "time": "—"}
        result["last_check"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        self.history.append({"url": url, **result})
        self.save_history()
        return result

    def check_selected(self):
        if not self.selected_url:
            messagebox.showinfo("Проверка", "Кликните по строке, чтобы выбрать сайт")
            return
        url = self.selected_url
        self.status_label.configure(text=f"Проверяю {url}...")
        self.update()
        self.results[url] = self.check_one(url)
        self.rebuild_rows()
        self.status_label.configure(text="Готово")
        self.log(f"Проверен {url}: {self.results[url]['status']}")

    def check_all(self):
        if not self.sites:
            messagebox.showinfo("Проверка", "Список сайтов пуст")
            return

        def worker():
            self.after(0, lambda: self.status_label.configure(text="Проверка всех сайтов..."))
            for url in list(self.sites):
                self.results[url] = self.check_one(url)
            self.after(0, self.rebuild_rows)
            self.after(0, lambda: self.status_label.configure(text="Готово"))
            self.after(0, lambda: self.log("Проверка всех сайтов завершена"))

        threading.Thread(target=worker, daemon=True).start()

    def toggle_auto(self):
        if self.auto_running:
            self.auto_running = False
            self.auto_btn.configure(text="Авто-проверка", fg_color=DANGER)
            self.log("Авто-проверка остановлена")
            return
        if not self.sites:
            messagebox.showinfo("Авто-проверка", "Сначала добавьте сайт")
            return
        self.auto_running = True
        self.auto_btn.configure(text="Стоп", fg_color=ACCENT)
        self.log(f"Авто-проверка запущена (каждые {self.interval_var.get()} сек)")
        threading.Thread(target=self.auto_loop, daemon=True).start()

    def auto_loop(self):
        while self.auto_running:
            self.after(0, self.check_all)
            try:
                interval = int(self.interval_var.get())
            except Exception:
                interval = 30
            for _ in range(interval):
                if not self.auto_running:
                    break
                time.sleep(1)

    def export_csv(self):
        if not self.sites:
            messagebox.showinfo("Экспорт", "Список пуст")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV файлы", "*.csv")],
            initialfile="monitoring_report.csv",
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["URL", "Статус", "HTTP-код", "Время (мс)", "Последняя проверка"])
            for url in self.sites:
                r = self.results.get(url, {})
                writer.writerow([url, r.get("status", "—"), r.get("code", "—"),
                                 r.get("time", "—"), r.get("last_check", "—")])
        self.log(f"Отчёт сохранён: {path}")
        messagebox.showinfo("Экспорт", "Отчёт успешно сохранён")


if __name__ == "__main__":
    app = SiteMonitorApp()
    app.mainloop()
