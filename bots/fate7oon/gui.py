# bots/fate7oon/gui.py
# -*- coding: utf-8 -*-

import sys
import os
import threading
from datetime import datetime, date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

try:
    import customtkinter as ctk
except ImportError:
    ctk = None

from fate7oon_bot import Fate7oonBot
from database import Database
from account_manager import AccountManager
from report_generator import ReportGenerator

TEMPLATES_DIR = Path(__file__).parent / "templates"


class Fate7oonGUI:
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.reporter = ReportGenerator(self.db)

        if ctk is None:
            print("customtkinter غير مثبت. شغّل: pip install customtkinter")
            return

        self.root = ctk.CTk()
        self.root.title("Fate7oon Bot v2.0")
        self.root.geometry("1000x700")

        self.tabview = ctk.CTkTabview(self.root)
        self.tabview.pack(fill="both", expand=True, padx=10, pady=10)

        self.tab_dashboard = self.tabview.add("لوحة التحكم")
        self._build_dashboard()

        self.tab_accounts = self.tabview.add("الحسابات")
        self._build_accounts()

        self.tab_reports = self.tabview.add("التقارير")
        self._build_reports()

        self.tab_settings = self.tabview.add("الإعدادات")
        self._build_settings()

        self.tab_templates = self.tabview.add("القوالب")
        self._build_templates()

        self._refresh()

    def _build_dashboard(self):
        self.status_label = ctk.CTkLabel(
            self.tab_dashboard, text="🟢 البوت شغال",
            font=("Arial", 20)
        )
        self.status_label.pack(pady=10)

        btn_frame = ctk.CTkFrame(self.tab_dashboard)
        btn_frame.pack(pady=10)

        self.btn_start = ctk.CTkButton(
            btn_frame, text="▶ تشغيل", command=self._toggle_bot,
            width=120, height=40
        )
        self.btn_start.grid(row=0, column=0, padx=5)

        ctk.CTkButton(
            btn_frame, text="⏸ إيقاف مؤقت", command=self._pause_bot,
            width=120, height=40
        ).grid(row=0, column=1, padx=5)

        ctk.CTkButton(
            btn_frame, text="⏹ إيقاف", command=self._stop_bot,
            width=120, height=40, fg_color="red", hover_color="darkred"
        ).grid(row=0, column=2, padx=5)

        log_label = ctk.CTkLabel(self.tab_dashboard, text="📋 السجل:", anchor="w")
        log_label.pack(fill="x", padx=10, pady=(20, 0))

        self.log_text = ctk.CTkTextbox(self.tab_dashboard, height=350)
        self.log_text.pack(fill="both", expand=True, padx=10, pady=10)
        self.log_text.configure(state="disabled")

    def _toggle_bot(self):
        if self.bot.running:
            self.bot.stop()
            self.btn_start.configure(text="▶ تشغيل")
        else:
            self.bot.running = True
            self.bot.paused.set()
            self.btn_start.configure(text="⏹ إيقاف")
            threading.Thread(target=self.bot.start_auto_mode, daemon=True).start()

    def _pause_bot(self):
        self.bot.toggle_pause()

    def _stop_bot(self):
        self.bot.stop()
        self.btn_start.configure(text="▶ تشغيل")

    def _build_accounts(self):
        list_frame = ctk.CTkFrame(self.tab_accounts)
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)

        ctk.CTkLabel(list_frame, text="📋 الحسابات", font=("Arial", 16)).pack(pady=5)

        self.accounts_listbox = ctk.CTkTextbox(list_frame, height=200)
        self.accounts_listbox.pack(fill="both", expand=True, padx=10, pady=10)

        form_frame = ctk.CTkFrame(self.tab_accounts)
        form_frame.pack(fill="x", padx=10, pady=10)

        ctk.CTkLabel(form_frame, text="إضافة حساب:").grid(row=0, column=0, padx=5, pady=5)
        self.entry_name = ctk.CTkEntry(form_frame, placeholder_text="الاسم", width=150)
        self.entry_name.grid(row=0, column=1, padx=5, pady=5)
        self.entry_server = ctk.CTkEntry(form_frame, placeholder_text="السيرفر", width=100)
        self.entry_server.grid(row=0, column=2, padx=5, pady=5)

        ctk.CTkButton(
            form_frame, text="➕ إضافة", command=self._add_account_gui,
            width=80
        ).grid(row=0, column=3, padx=5, pady=5)

    def _add_account_gui(self):
        name = self.entry_name.get().strip()
        server = self.entry_server.get().strip()
        if name:
            self.bot.account_manager.add_account(name, server)
            self.entry_name.delete(0, "end")
            self.entry_server.delete(0, "end")

    def _refresh_accounts(self):
        if not hasattr(self, 'accounts_listbox'):
            return
        self.accounts_listbox.configure(state="normal")
        self.accounts_listbox.delete("1.0", "end")
        accounts = self.bot.account_manager.get_all_accounts()
        for a in accounts:
            status = "🟢" if a.is_active else "🔴"
            self.accounts_listbox.insert("end", f"{status} {a.name} (LVL {a.level}) - {a.server}\n")
        self.accounts_listbox.configure(state="disabled")

    def _build_reports(self):
        ctk.CTkLabel(self.tab_reports, text="📊 التقارير", font=("Arial", 16)).pack(pady=10)

        btn_frame = ctk.CTkFrame(self.tab_reports)
        btn_frame.pack(pady=10)

        ctk.CTkButton(btn_frame, text="تقرير يومي", command=self._show_daily_report).grid(row=0, column=0, padx=5)
        ctk.CTkButton(btn_frame, text="تقرير أسبوعي", command=self._show_weekly_report).grid(row=0, column=1, padx=5)

        self.report_text = ctk.CTkTextbox(self.tab_reports, height=400)
        self.report_text.pack(fill="both", expand=True, padx=10, pady=10)
        self.report_text.configure(state="disabled")

    def _show_daily_report(self):
        if self.bot.current_account_id:
            msg = self.reporter.daily_report(self.bot.current_account_id)
            self.report_text.configure(state="normal")
            self.report_text.delete("1.0", "end")
            self.report_text.insert("1.0", msg)
            self.report_text.configure(state="disabled")

    def _show_weekly_report(self):
        if self.bot.current_account_id:
            msg = self.reporter.weekly_report(self.bot.current_account_id)
            self.report_text.configure(state="normal")
            self.report_text.delete("1.0", "end")
            self.report_text.insert("1.0", msg)
            self.report_text.configure(state="disabled")

    def _build_settings(self):
        ctk.CTkLabel(self.tab_settings, text="⚙️ الإعدادات", font=("Arial", 16)).pack(pady=10)

        tasks_frame = ctk.CTkFrame(self.tab_settings)
        tasks_frame.pack(pady=10, padx=10, fill="x")

        ctk.CTkLabel(tasks_frame, text="المهام:").pack(anchor="w", padx=10, pady=5)

        self.task_vars = {}
        tasks_map = {
            "collect_resources": "جمع الموارد",
            "train_troops": "تدريب الجنود",
            "attack_bosses": "هجوم الزعماء",
            "daily_events": "الأحداث اليومية"
        }
        for key, label in tasks_map.items():
            var = ctk.BooleanVar(value=self.bot.config["tasks"].get(key, True))
            cb = ctk.CTkCheckBox(tasks_frame, text=label, variable=var,
                                  command=lambda k=key, v=var: self._toggle_task(k, v))
            cb.pack(anchor="w", padx=20, pady=2)
            self.task_vars[key] = var

        ai_frame = ctk.CTkFrame(self.tab_settings)
        ai_frame.pack(pady=10, padx=10, fill="x")

        ctk.CTkLabel(ai_frame, text="الذكاء الاصطناعي:").pack(anchor="w", padx=10, pady=5)
        self.ai_key_entry = ctk.CTkEntry(ai_frame, placeholder_text="API Key", width=300)
        self.ai_key_entry.pack(padx=20, pady=5, anchor="w")
        if self.bot.config.get("ai", {}).get("api_key"):
            self.ai_key_entry.insert(0, self.bot.config["ai"]["api_key"])

        ctk.CTkButton(ai_frame, text="💾 حفظ", command=self._save_settings, width=100).pack(pady=10)

    def _toggle_task(self, key, var):
        self.bot.config["tasks"][key] = var.get()
        self.bot.save_config()

    def _save_settings(self):
        if "ai" not in self.bot.config:
            self.bot.config["ai"] = {}
        self.bot.config["ai"]["api_key"] = self.ai_key_entry.get()
        self.bot.save_config()

    def _build_templates(self):
        ctk.CTkLabel(self.tab_templates, text="📦 القوالب", font=("Arial", 16)).pack(pady=10)

        self.templates_listbox = ctk.CTkTextbox(self.tab_templates, height=300)
        self.templates_listbox.pack(fill="both", expand=True, padx=10, pady=10)
        self.templates_listbox.configure(state="disabled")

    def _refresh_templates(self):
        if not hasattr(self, 'templates_listbox'):
            return
        self.templates_listbox.configure(state="normal")
        self.templates_listbox.delete("1.0", "end")
        for f in sorted(Path(TEMPLATES_DIR).glob("*.png")):
            self.templates_listbox.insert("end", f"📷 {f.stem}\n")
        self.templates_listbox.configure(state="disabled")

    def _refresh(self):
        if self.bot.running:
            status = "🟢 شغال" if self.bot.paused.is_set() else "⏸ موقف مؤقت"
        else:
            status = "🔴 متوقف"
        if hasattr(self, 'status_label') and self.status_label:
            self.status_label.configure(text=status)

        self._refresh_accounts()
        self._refresh_templates()

        if self.root:
            self.root.after(2000, self._refresh)

    def run(self):
        if self.root:
            self.root.mainloop()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Fate7oon Bot GUI")
    parser.add_argument("--daemon", action="store_true", help="تشغيل البوت في الخلفية مع GUI")
    args = parser.parse_args()

    bot = Fate7oonBot()
    gui = Fate7oonGUI(bot)

    if args.daemon:
        threading.Thread(target=bot.start_auto_mode, daemon=True).start()

    gui.run()


if __name__ == "__main__":
    main()
