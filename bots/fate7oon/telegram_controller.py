#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
وحدة التحكم عن طريق تليجرام - بوت الفاتحون
تشغيل: python telegram_controller.py

الأوامر:
/start      - تشغيل البوت التلقائي
/stop       - إيقاف البوت كلياً
/pause      - إيقاف مؤقت / استئناف
/status     - حالة البوت
/screen     - لقطة شاشة
/log [n]    - آخر n سطر من السجل
/tasks      - عرض المهام المفعلة
/task <اسم> on/off - تفعيل/إلغاء مهمة
/config     - عرض الإعدادات
/cycle      - تشغيل دورة كاملة دلوقتي
/run <مهمة>  - تشغيل مهمة محددة
/help       - المساعدة

المكتبة المطلوبة: python-telegram-bot
"""

import asyncio
import io
import json
import logging
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from threading import Thread, Event

# منع تسجيل مكتبة telebot (عشان ما يضربش السجل بتاعنا)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)

from fate7oon_bot import Fate7oonBot, BASE_DIR, CONFIG_FILE, LOGS_DIR, TEMPLATES_DIR, log
from report_generator import ReportGenerator

# ======================== إعدادات التليجرام ========================

TELEGRAM_CONFIG_FILE = BASE_DIR / "telegram_config.json"

def load_telegram_config():
    default = {
        "token": "8786764689:AAFeuCvMc73ktK6c7sQ9w36H0I-AYyExnfk",
        "allowed_chat_ids": [],
        "allow_all": True,
        "notify_on_cycle": True,
        "notify_on_error": True
    }
    if TELEGRAM_CONFIG_FILE.exists():
        try:
            with open(TELEGRAM_CONFIG_FILE, "r", encoding="utf-8") as f:
                user = json.load(f)
            default.update(user)
        except Exception as e:
            log.error(f"فشل تحميل إعدادات التليجرام: {e}")
    else:
        with open(TELEGRAM_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(default, f, indent=4, ensure_ascii=False)
        log.info(f"تم إنشاء {TELEGRAM_CONFIG_FILE} - عدل التوكن وشغله تاني")
    return default

telegram_cfg = load_telegram_config()
BOT_TOKEN = telegram_cfg["token"]
ALLOWED_CHAT_IDS = telegram_cfg["allowed_chat_ids"]
ALLOW_ALL = telegram_cfg["allow_all"]

# ======================== وحدة التحكم ========================

class TelegramBot:
    def __init__(self, game_bot):
        self.game = game_bot
        self.application = None
        self.last_screen_path = None
        self._log_buffer = []
        self.reporter = ReportGenerator(self.game.db)

    def is_authorized(self, chat_id):
        if ALLOW_ALL:
            return True
        return chat_id in ALLOWED_CHAT_IDS

    # ---------- معالجة الأوامر ----------

    async def cmd_start(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        if self.game.running and self.game.paused.is_set():
            await update.message.reply_text("البوت شغال بالفعل ✅")
            return
        self.game.running = True
        self.game.paused.set()
        await update.message.reply_text("✅ تم تشغيل البوت")

    async def cmd_stop(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        self.game.stop()
        await update.message.reply_text("⏹ تم إيقاف البوت")

    async def cmd_pause(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        self.game.toggle_pause()
        status = "🔄 مستأنف" if self.game.paused.is_set() else "⏸ متوقف مؤقت"
        await update.message.reply_text(status)

    async def cmd_status(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        running = "🟢 شغال" if self.game.running else "🔴 متوقف"
        paused = "⏸ متوقف مؤقت" if not self.game.paused.is_set() else "▶ عادي"
        templates = f"📦 {len(self.game.templates)} قالب"
        tasks = self.game.config.get("tasks", {})
        tasks_str = "\n".join([
            f"  {'🟢' if v else '🔴'} {k}"
            for k, v in tasks.items()
        ]) if tasks else "  (مفيش)"
        msg = (
            f"🤖 *حالة البوت*\n"
            f"الحالة: {running}\n"
            f"{paused}\n"
            f"{templates}\n"
            f"*المهام:*\n{tasks_str}"
        )
        await update.message.reply_text(msg, parse_mode="Markdown")

    async def cmd_screen(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        try:
            import pyautogui
            screenshot = pyautogui.screenshot()
            buf = io.BytesIO()
            screenshot.save(buf, format="PNG")
            buf.seek(0)
            await update.message.reply_photo(buf, caption=f"🖥 لقطة {datetime.now().strftime('%H:%M:%S')}")
        except Exception as e:
            await update.message.reply_text(f"❌ خطأ في التصوير: {e}")

    async def cmd_log(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        n = 10
        if context.args and context.args[0].isdigit():
            n = min(int(context.args[0]), 100)

        # أحدث ملف سجل
        log_files = sorted(Path(LOGS_DIR).glob("*.log"), reverse=True)
        if not log_files:
            await update.message.reply_text("مفيش سجل")
            return
        try:
            with open(log_files[0], "r", encoding="utf-8") as f:
                lines = f.readlines()
            last_lines = lines[-n:]
            text = "".join(last_lines)
            if len(text) > 4000:
                text = text[-4000:]
            await update.message.reply_text(f"📋 *آخر {n} سطر:*\n```\n{text}\n```", parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"❌ خطأ: {e}")

    async def cmd_tasks(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        tasks = self.game.config.get("tasks", {})
        if not tasks:
            await update.message.reply_text("مفيش مهام في الإعدادات")
            return
        lines = ["📋 *المهام:*"]
        for k, v in tasks.items():
            icon = "🟢" if v else "🔴"
            name_map = {
                "collect_resources": "جمع الموارد",
                "train_troops": "تدريب الجنود",
                "attack_bosses": "هجوم الزعماء",
                "daily_events": "الأحداث اليومية"
            }
            name = name_map.get(k, k)
            lines.append(f"{icon} {name}  `/task {k} {'off' if v else 'on'}`")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def cmd_task(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        if len(context.args) < 2:
            await update.message.reply_text("استخدم: `/task <الاسم> on/off`", parse_mode="Markdown")
            return
        task_name = context.args[0]
        value = context.args[1].lower()
        if task_name not in self.game.config.get("tasks", {}):
            await update.message.reply_text(f"المهمة '{task_name}' مش موجودة")
            return
        if value == "on":
            self.game.config["tasks"][task_name] = True
            self.game.save_config()
            await update.message.reply_text(f"🟢 تم تفعيل {task_name}")
        elif value == "off":
            self.game.config["tasks"][task_name] = False
            self.game.save_config()
            await update.message.reply_text(f"🔴 تم إلغاء {task_name}")
        else:
            await update.message.reply_text("استخدم on أو off بس")

    async def cmd_config(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        cfg = {k: v for k, v in self.game.config.items() if k != "emulator"}
        text = json.dumps(cfg, indent=2, ensure_ascii=False)
        if len(text) > 4000:
            text = text[:4000]
        await update.message.reply_text(f"⚙️ *الإعدادات:*\n```\n{text}\n```", parse_mode="Markdown")

    async def cmd_cycle(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        await update.message.reply_text("🔄 بدء دورة كاملة...")
        try:
            self.game.full_routine()
            await update.message.reply_text("✅ تمت الدورة")
        except Exception as e:
            await update.message.reply_text(f"❌ خطأ: {e}")

    async def cmd_run(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        if not context.args:
            await update.message.reply_text(
                "استخدم: `/run <المهمة>`\n"
                "المهام: resources, troops, boss, events", parse_mode="Markdown")
            return
        task = context.args[0].lower()
        task_map = {
            "resources": ("جمع الموارد", self.game.collect_resources),
            "troops": ("تدريب الجنود", self.game.train_troops),
            "boss": ("هجوم الزعماء", self.game.attack_boss),
            "events": ("الأحداث اليومية", self.game.daily_events),
        }
        if task not in task_map:
            await update.message.reply_text(f"مهمة مش معروفة: {task}")
            return
        name, func = task_map[task]
        await update.message.reply_text(f"🔄 بدء {name}...")
        try:
            result = func()
            icon = "✅" if result else "⚠️"
            await update.message.reply_text(f"{icon} {name}: {'نجاح' if result else 'فشل / مش متاح'}")
        except Exception as e:
            await update.message.reply_text(f"❌ خطأ: {e}")

    async def cmd_help(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id) and not ALLOW_ALL:
            await update.message.reply_text("⛔ مش مخول")
            return
        help_text = (
            "🤖 *بوت الفاتحون - التحكم عن بعد*\n\n"
            "/start - تشغيل البوت\n"
            "/stop - إيقاف البوت\n"
            "/pause - إيقاف مؤقت/استئناف\n"
            "/status - حالة البوت\n"
            "/screen - لقطة شاشة\n"
            "/log [n] - آخر n سطر\n"
            "/tasks - عرض المهام\n"
            "/task <اسم> on/off - تفعيل مهمة\n"
            "/config - الإعدادات\n"
            "/cycle - تشغيل دورة كاملة\n"
            "/run <مهمة> - تشغيل مهمة (resources/troops/boss/events)\n"
            "/accounts - قائمة الحسابات\n"
            "/add_account <اسم> [سيرفر] - إضافة حساب\n"
            "/switch <id> - تبديل الحساب النشط\n"
            "/remove_account <id> - حذف حساب\n"
            "/cycle_all - تشغيل دورة لكل الحسابات\n"
            "/report [daily|weekly|csv] - عرض تقرير\n"
            "/help - المساعدة"
        )
        await update.message.reply_text(help_text, parse_mode="Markdown")

    async def cmd_accounts(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        accounts = self.game.account_manager.get_all_accounts()
        if not accounts:
            await update.message.reply_text("📋 مفيش حسابات مسجلة.\nاستخدم /add_account <الاسم> [السيرفر]")
            return
        lines = ["📋 *الحسابات:*"]
        for a in accounts:
            status = "🟢 نشط" if a.is_active else "🔴 موقف"
            last = f"آخر دخول: {a.last_login.strftime('%m/%d %H:%M')}" if a.last_login else "لم يسجل"
            lines.append(f"• {a.name} (LVL {a.level}) - {status} - {last}")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def cmd_add_account(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        if len(context.args) < 1:
            await update.message.reply_text("استخدم: `/add_account <الاسم> [السيرفر]`", parse_mode="Markdown")
            return
        name = context.args[0]
        server = context.args[1] if len(context.args) > 1 else ""
        aid = self.game.account_manager.add_account(name, server)
        await update.message.reply_text(f"✅ تمت إضافة {name} (ID: {aid})")

    async def cmd_switch(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        if not context.args:
            await update.message.reply_text("استخدم: `/switch <account_id>`", parse_mode="Markdown")
            return
        try:
            aid = int(context.args[0])
            if self.game.account_manager.switch_to(aid):
                self.game.current_account_id = aid
                await update.message.reply_text(f"✅ التبديل إلى {self.game.account_manager.current_account.name}")
            else:
                await update.message.reply_text("❌ الحساب غير موجود")
        except ValueError:
            await update.message.reply_text("❌ id يجب أن يكون رقم")

    async def cmd_remove_account(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        if not context.args:
            await update.message.reply_text("استخدم: `/remove_account <account_id>`", parse_mode="Markdown")
            return
        try:
            aid = int(context.args[0])
            self.game.account_manager.remove_account(aid)
            await update.message.reply_text(f"✅ تمت إزالة الحساب ID {aid}")
        except ValueError:
            await update.message.reply_text("❌ id يجب أن يكون رقم")

    async def cmd_cycle_all(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        await update.message.reply_text("🔄 بدء دورة لكل الحسابات...")
        results = self.game.account_manager.run_cycle_for_all(self.game)
        lines = ["📋 *نتائج الدورة:*"]
        for name, status in results.items():
            icon = "✅" if status == "success" else "❌"
            lines.append(f"{icon} {name}: {status}")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def cmd_report(self, update, context):
        chat_id = update.effective_chat.id
        if not self.is_authorized(chat_id):
            await update.message.reply_text("⛔ مش مخول")
            return
        aid = self.game.current_account_id
        if not aid:
            await update.message.reply_text("❌ ما في حساب محدد. استخدم /switch أولاً")
            return
        report_type = context.args[0] if context.args else "daily"
        if report_type == "daily":
            msg = self.reporter.daily_report(aid)
        elif report_type == "weekly":
            msg = self.reporter.weekly_report(aid)
        elif report_type == "csv":
            from datetime import date
            csv_data = self.reporter.export_csv(aid)
            await update.message.reply_document(
                io.BytesIO(csv_data.encode("utf-8")),
                filename=f"report_{date.today().isoformat()}.csv",
                caption="📊 تقرير CSV"
            )
            return
        else:
            msg = "استخدم: `/report daily|weekly|csv`"
        await update.message.reply_text(msg, parse_mode="Markdown")

    async def handle_unauthorized(self, update, context):
        chat_id = update.effective_chat.id
        await update.message.reply_text(
            f"⛔ مش مخول. chat_id الخاص بك: `{chat_id}`\n"
            f"أضف هذا ID إلى allowed_chat_ids في telegram_config.json",
            parse_mode="Markdown"
        )

    # ---------- التشغيل ----------

    async def setup(self):
        from telegram.ext import Application, CommandHandler

        self.application = Application.builder().token(BOT_TOKEN).build()

        handlers = [
            ("start", self.cmd_start),
            ("stop", self.cmd_stop),
            ("pause", self.cmd_pause),
            ("status", self.cmd_status),
            ("screen", self.cmd_screen),
            ("screenshot", self.cmd_screen),
            ("log", self.cmd_log),
            ("tasks", self.cmd_tasks),
            ("task", self.cmd_task),
            ("config", self.cmd_config),
            ("cycle", self.cmd_cycle),
            ("run", self.cmd_run),
            ("help", self.cmd_help),
            ("accounts", self.cmd_accounts),
            ("add_account", self.cmd_add_account),
            ("switch", self.cmd_switch),
            ("remove_account", self.cmd_remove_account),
            ("cycle_all", self.cmd_cycle_all),
            ("report", self.cmd_report),
        ]

        for cmd, handler in handlers:
            self.application.add_handler(CommandHandler(cmd, handler))

        log.info("تم تجهيز بوت التليجرام")

    def run_polling(self):
        if not self.application:
            asyncio.run(self.setup())
        log.info("بدء استقبال أوامر التليجرام...")
        self.application.run_polling(allowed_updates=["message"])

    def run_async(self):
        self.run_polling()


# ======================== التشغيل الموحد ========================

def main():
    # Fix console encoding
    import sys as _sys
    if hasattr(_sys.stdout, 'reconfigure'):
        try:
            _sys.stdout.reconfigure(encoding='utf-8', errors='replace')
            _sys.stderr.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass

    print("=" * 50)
    print("Fate7oon Bot - Telegram Controller")
    print("=" * 50)

    # Check token
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("\n[X] Edit token in telegram_config.json first!")
        print("    Get it from @BotFather on Telegram")
        print("    File: " + str(TELEGRAM_CONFIG_FILE))
        sys.exit(1)

    # Setup
    game_bot = Fate7oonBot()
    tg_bot = TelegramBot(game_bot)

    # Start Telegram - this blocks and handles everything
    log.info("Starting Telegram bot...")
    tg_bot.run_polling()


if __name__ == "__main__":
    main()
