#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
بوت أتمتة لعبة الفاتحون - Fate7oon Automation Bot
 supports Android Emulator (BlueStacks, LDPlayer, Nox)

الميزات:
- وضع التعلم (Training Mode) لتصوير عناصر اللعبة
- جمع الموارد التلقائي (خشب، ذهب، طعام، حديد)
- تدريب الجنود التلقائي
- هجوم الزعماء والأحداث اليومية
- المهام الروتينية بالكامل

التشغيل:
  python fate7oon_bot.py --mode train   ← لتصوير العناصر أول مرة
  python fate7oon_bot.py --mode auto    ← للتشغيل التلقائي

التحكم:
  F6  ← إيقاف مؤقت (Pause)
  F9  ← إيقاف كامل (Stop)
"""

import pyautogui
import time
import cv2
import numpy as np
import os
import json
import logging
import sys
import argparse
from datetime import datetime
from pathlib import Path
from threading import Event
from database import Database
from account_manager import AccountManager
from ai_analyzer import AIAnalyzer
from vision import VisionEngine

# ======================== الإعدادات الأساسية ========================

BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / "templates"
LOGS_DIR = BASE_DIR / "logs"
CONFIG_FILE = BASE_DIR / "config.json"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"

DELAY_BETWEEN_ACTIONS = 0.8
DEFAULT_CONFIDENCE = 0.75
EMULATOR_WINDOW_NAME = ""  # اتركه فارغ للشاشة كاملة، أو حط اسم النافذة

# إعداد السجل (Logging)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / f"bot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger("Fate7oonBot")

# ======================== فئة البوت الرئيسية ========================

class Fate7oonBot:
    def __init__(self):
        self.running = True
        self.paused = Event()
        self.paused.set()  # not paused
        self.config = self.load_config()
        self.templates = self.load_templates()
        self.emulator_region = None
        self.setup_emulator_region()
        self.vision = VisionEngine(TEMPLATES_DIR)
        self.db = Database()
        self.current_account_id = None
        self.current_session_id = None
        self.db_account = None
        self.account_manager = AccountManager(self.db)
        self.ai = AIAnalyzer(
            provider=self.config.get("ai", {}).get("provider", "openai"),
            api_key=self.config.get("ai", {}).get("api_key", "")
        )

    def set_account(self, account_id: int) -> bool:
        account = self.db.get_account(account_id)
        if account:
            self.current_account_id = account_id
            self.db_account = account
            return True
        return False

    def start_bot_session(self):
        if self.current_account_id:
            self.current_session_id = self.db.start_session(self.current_account_id)

    def end_bot_session(self, status="completed", error=""):
        if self.current_session_id:
            self.db.end_session(self.current_session_id, status, error)
            self.current_session_id = None

    def smart_find(self, template_name, screenshot=None, confidence=None):
        """Hybrid search: OpenCV first, then LLM fallback"""
        pos = self.find_image(template_name, confidence)
        if pos:
            return pos
        if self.ai.is_available:
            if screenshot is None:
                import pyautogui
                screenshot = pyautogui.screenshot()
            element = self.ai.find_element(screenshot, template_name)
            if element:
                center_x = element.x + element.width // 2
                center_y = element.y + element.height // 2
                log.info(f"LLM وجد '{template_name}' عند ({center_x}, {center_y})")
                return (center_x, center_y)
        return None

    def analyze_and_act(self, screenshot=None):
        """Analyze full screen with LLM and return action"""
        if not self.ai.is_available:
            return None
        if screenshot is None:
            import pyautogui
            screenshot = pyautogui.screenshot()
        analysis = self.ai.analyze_screen(screenshot)
        desc = getattr(analysis, 'description', '')
        log.info(f"تحليل LLM: {analysis.state} - {desc}")
        for alert in analysis.alerts:
            log.warning(f"تنبيه LLM: {alert}")
        if hasattr(analysis, 'recommended_action') and analysis.recommended_action:
            log.info(f"الإجراء المقترح: {analysis.recommended_action}")
        return analysis

    # ---------- الإعدادات ----------

    def load_config(self):
        default_config = {
            "emulator": {
                "type": "bluestacks",
                "window_name": "",
                "use_region": False,
                "region": {"left": 0, "top": 0, "width": 1920, "height": 1080}
            },
            "confidence": {
                "general": 0.75,
                "resources": 0.7,
                "buttons": 0.8
            },
            "delays": {
                "between_actions": 0.8,
                "after_click": 0.5,
                "long_wait": 3.0,
                "loop_interval": 30.0
            },
            "tasks": {
                "collect_resources": True,
                "train_troops": True,
                "attack_bosses": True,
                "daily_events": True
            },
            "resources_gathering_cycle": 300,
            "training_cycle": 600,
            "attack_cycle": 900,
            "ai": {
                "provider": "openai",
                "api_key": "",
                "use_llm_fallback": True,
                "cache_ttl": 60,
                "min_interval": 3.0
            },
            "vision": {
                "use_enhanced": True,
                "use_preprocess": True,
                "multi_scale": True,
                "feature_matching": True,
                "scales": [0.8, 0.9, 1.0, 1.1, 1.2]
            }
        }
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    user_config = json.load(f)
                default_config.update(user_config)
                log.info("تم تحميل الإعدادات من config.json")
            except Exception as e:
                log.warning(f"فشل تحميل الإعدادات: {e}")
        else:
            self.save_config(default_config)
            log.info("تم إنشاء config.json افتراضي")
        return default_config

    def save_config(self, config=None):
        if config is None:
            config = self.config
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
        log.info("تم حفظ الإعدادات")

    def load_templates(self):
        templates = {}
        if not TEMPLATES_DIR.exists():
            TEMPLATES_DIR.mkdir(parents=True)
            return templates
        for f in TEMPLATES_DIR.glob("*.png"):
            name = f.stem
            img = cv2.imread(str(f))
            if img is not None:
                templates[name] = img
                log.info(f"تم تحميل القالب: {name}")
        log.info(f"إجمالي القوالب: {len(templates)}")
        return templates

    def setup_emulator_region(self):
        try:
            import win32gui
            window_name = self.config["emulator"]["window_name"]
            if window_name:
                hwnd = win32gui.FindWindow(None, window_name)
                if hwnd:
                    rect = win32gui.GetWindowRect(hwnd)
                    self.emulator_region = (rect[0], rect[1], rect[2]-rect[0], rect[3]-rect[1])
                    log.info(f"تم العثور على نافذة: {window_name} -> {self.emulator_region}")
                    return
            if self.config["emulator"]["use_region"]:
                r = self.config["emulator"]["region"]
                self.emulator_region = (r["left"], r["top"], r["width"], r["height"])
                log.info(f"تم استخدام المنطقة المحددة: {self.emulator_region}")
        except ImportError:
            log.warning("win32gui غير متاح. سيتم استخدام الشاشة كاملة.")

    # ---------- البحث عن الصور ----------

    def find_image(self, template_name, confidence=None, region=None):
        if template_name not in self.templates:
            if template_name not in self.vision.templates:
                log.warning(f"القالب '{template_name}' غير موجود")
                return None
        if confidence is None:
            confidence = self.config["confidence"]["general"]

        if region is None and self.emulator_region:
            region = self.emulator_region

        try:
            import pyautogui
            screenshot = pyautogui.screenshot(region=region)
            screenshot_np = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
            h, w = screenshot_np.shape[:2]
            if h == 0 or w == 0:
                return None

            # Tier 1: Original OpenCV template matching (fast)
            if template_name in self.templates:
                template = self.templates[template_name]
                th, tw = template.shape[:2]
                result = cv2.matchTemplate(screenshot_np, template, cv2.TM_CCOEFF_NORMED)
                _, max_val, _, max_loc = cv2.minMaxLoc(result)
                if max_val >= confidence:
                    center_x = max_loc[0] + tw // 2
                    center_y = max_loc[1] + th // 2
                    if region:
                        center_x += region[0]
                        center_y += region[1]
                    log.info(f"OpenCV وجد '{template_name}' (ثقة: {max_val:.2f})")
                    return (center_x, center_y)

            # Tier 2: Enhanced vision engine (multi-scale + features)
            if self.config.get("vision", {}).get("use_enhanced", True):
                pos = self.vision.find_best(template_name, screenshot_np, confidence=confidence * 0.85)
                if pos:
                    if region:
                        pos = (pos[0] + region[0], pos[1] + region[1])
                    log.info(f"Vision Engine وجد '{template_name}' عند ({pos[0]}, {pos[1]})")
                    return pos

            # Tier 3: LLM fallback
            if self.config.get("ai", {}).get("use_llm_fallback", False) and self.ai.is_available:
                element = self.ai.find_element(screenshot, template_name)
                if element:
                    center_x = element.x + element.width // 2
                    center_y = element.y + element.height // 2
                    if region:
                        center_x += region[0]
                        center_y += region[1]
                    log.info(f"LLM وجد '{template_name}' عند ({center_x}, {center_y})")
                    return (center_x, center_y)

            log.debug(f"لم أجد '{template_name}'")
            return None
        except Exception as e:
            log.error(f"خطأ في البحث عن '{template_name}': {e}")
            return None

    def click_image(self, template_name, confidence=None, region=None, delay=None):
        pos = self.find_image(template_name, confidence, region)
        if pos:
            pyautogui.click(pos[0], pos[1])
            if delay is None:
                delay = self.config["delays"]["after_click"]
            time.sleep(delay)
            return True
        return False

    def wait_for_image(self, template_name, timeout=10, confidence=None):
        start = time.time()
        while time.time() - start < timeout:
            pos = self.find_image(template_name, confidence)
            if pos:
                return pos
            time.sleep(0.5)
        log.warning(f"انتهت مهلة انتظار '{template_name}'")
        return None

    # ---------- وضع التعلم (تصوير العناصر) ----------

    def train_mode(self):
        log.info("=" * 50)
        log.info("وضع التعلم - هنتصور عناصر اللعبة")
        log.info("= هتتصور العناصر واحدة واحدة =")
        log.info("F6 ← إعادة التصوير")
        log.info("F9 ← إنهاء")
        log.info("=" * 50)

        element_names = [
            "resource_wood", "resource_gold", "resource_food", "resource_iron",
            "train_button", "barracks", "attack_button", "boss_icon",
            "event_icon", "daily_reward", "collect_button", "close_button",
            "confirm_button", "cancel_button", "next_button", "back_button",
            "village_view", "world_map", "alliance_icon", "shop_icon",
            "main_menu", "inventory", "mail_icon", "settings_icon"
        ]

        # خلينا المستخدم يختار إيه العناصر اللي عاوز يصورها
        log.info("العناصر المتاحة للتصوير:")
        for i, name in enumerate(element_names, 1):
            log.info(f"  {i}. {name}")
        log.info("  أو اكتب 'all' لتصوير الكل")
        log.info("  أو اكتب أرقام العناصر اللي عاوزها (مثال: 1 3 5 8)")

        choice = input("\nاختيارك: ").strip().lower()
        if choice == "all":
            selected = list(range(len(element_names)))
        else:
            try:
                nums = [int(x) for x in choice.split()]
                selected = [n-1 for n in nums if 1 <= n <= len(element_names)]
            except ValueError:
                log.error("إدخال غير صحيح")
                return

        log.info(f"\nهتتصور {len(selected)} عنصر.")
        log.info("جهز اللعبة على الشاشة. عند كل عنصر هتضغط Enter للتصوير.\n")
        time.sleep(2)

        for idx in selected:
            name = element_names[idx]
            log.info(f"→ جهز عنصر '{name}' في منتصف الشاشة واضغط Enter")
            input()
            self.capture_template(name)
            log.info(f"✓ تم تصوير '{name}'\n")

        log.info("انتهى التصوير!")
        log.info("القالب محفوظة في مجلد templates/")
        log.info("تقدير تشغل البوت: python fate7oon_bot.py --mode auto")

    def capture_template(self, name):
        log.info("التقط الشاشة...")
        time.sleep(0.5)
        screenshot = pyautogui.screenshot()
        log.info("الآن حدد المنطقة المطلوبة بالماوس (اضغط واسحب)")
        log.info("هتظهر نافذة اختيار المنطقة خلال 3 ثواني...")
        time.sleep(1)

        region = self.select_region_manually(screenshot)
        if region:
            x1, y1, x2, y2 = region
            cropped = screenshot.crop((x1, y1, x2, y2))
            path = TEMPLATES_DIR / f"{name}.png"
            cropped.save(path)
            log.info(f"تم حفظ القالب: {path}")
            img = cv2.imread(str(path))
            self.templates[name] = img

    def select_region_manually(self, screenshot):
        try:
            import tkinter as tk
            from PIL import ImageTk

            root = tk.Tk()
            root.attributes("-fullscreen", True)
            root.attributes("-alpha", 0.3)
            root.configure(bg="grey")

            canvas = tk.Canvas(root, cursor="cross")
            canvas.pack(fill=tk.BOTH, expand=True)

            img_tk = ImageTk.PhotoImage(screenshot)
            canvas.create_image(0, 0, anchor=tk.NW, image=img_tk)

            rect = {"x1": 0, "y1": 0, "x2": 0, "y2": 0}
            current_rect = None
            result = []

            def on_press(event):
                rect["x1"] = event.x
                rect["y1"] = event.y
                if current_rect:
                    canvas.delete(current_rect)

            def on_drag(event):
                nonlocal current_rect
                if current_rect:
                    canvas.delete(current_rect)
                current_rect = canvas.create_rectangle(
                    rect["x1"], rect["y1"], event.x, event.y,
                    outline="red", width=3
                )

            def on_release(event):
                rect["x2"] = event.x
                rect["y2"] = event.y
                result.append((
                    min(rect["x1"], rect["x2"]),
                    min(rect["y1"], rect["y2"]),
                    max(rect["x1"], rect["x2"]),
                    max(rect["y1"], rect["y2"])
                ))
                root.quit()

            canvas.bind("<ButtonPress-1>", on_press)
            canvas.bind("<B1-Motion>", on_drag)
            canvas.bind("<ButtonRelease-1>", on_release)

            root.mainloop()
            root.destroy()
            if result:
                return result[0]
        except Exception as e:
            log.error(f"خطأ في اختيار المنطقة: {e}")
            # Fallback: اطلب إحداثيات يدوية
            try:
                print("أدخل إحداثيات المنطقة (يسار أعلى يمين أسفل) مثال: 100 200 300 400")
                coords = input(": ").strip().split()
                if len(coords) == 4:
                    return tuple(int(c) for c in coords)
            except:
                pass
        return None

    # ---------- المهام ----------

    def collect_resources(self):
        log.info("--- بدء جمع الموارد ---")
        collected = False

        if self.click_image("resource_wood", confidence=self.config["confidence"]["resources"]):
            time.sleep(self.config["delays"]["long_wait"])
            self.click_image("collect_button")
            collected = True

        if self.click_image("resource_gold", confidence=self.config["confidence"]["resources"]):
            time.sleep(self.config["delays"]["long_wait"])
            self.click_image("collect_button")
            collected = True

        if self.click_image("resource_food", confidence=self.config["confidence"]["resources"]):
            time.sleep(self.config["delays"]["long_wait"])
            self.click_image("collect_button")
            collected = True

        if self.click_image("resource_iron", confidence=self.config["confidence"]["resources"]):
            time.sleep(self.config["delays"]["long_wait"])
            self.click_image("collect_button")
            collected = True

        if collected:
            log.info("✓ تم جمع الموارد")

        self.click_image("close_button")
        return collected

    def open_barracks(self):
        log.info("--- فتح الثكنة ---")
        if self.click_image("barracks"):
            time.sleep(1)
            return True
        if self.click_image("train_button"):
            time.sleep(1)
            return True
        return False

    def train_troops(self):
        log.info("--- بدء تدريب الجنود ---")
        if not self.open_barracks():
            log.warning("لم أجد الثكنة")
            return False

        # Search for trainable units and train them
        troop_types = ["troop_t1", "troop_t2", "troop_t3", "troop_cavalry", "troop_archer"]
        trained = False
        for troop in troop_types:
            if self.click_image(troop, confidence=0.7):
                log.info(f"تدريب: {troop}")
                time.sleep(0.5)
                self.click_image("confirm_button" if "confirm_button" in self.templates else "train_button")
                time.sleep(1)
                trained = True

        self.click_image("close_button")
        if trained:
            log.info("✓ تم تدريب الجنود")
        return trained

    def attack_boss(self):
        log.info("--- بدء هجوم الزعماء ---")
        # هنتحرك لخريطة العالم
        if not self.click_image("world_map"):
            log.warning("ما لقيتش خريطة العالم")
            return False

        time.sleep(2)
        # دور على الزعيم
        if self.click_image("boss_icon", confidence=0.7):
            time.sleep(1)
            if self.click_image("attack_button"):
                log.info("✓ تم الهجوم على الزعيم")
                time.sleep(self.config["delays"]["long_wait"])
                self.click_image("collect_button")
                self.click_image("close_button")
                return True

        self.click_image("back_button")
        return False

    def daily_events(self):
        log.info("--- بدء الأحداث اليومية ---")
        if not self.click_image("event_icon"):
            log.info("ما لقيتش أيقونة الأحداث")
            return False

        time.sleep(2)
        # حقق على الأحداث المتاحة
        event_buttons = ["daily_reward", "active_event", "event_start", "participate_button"]
        for btn in event_buttons:
            if self.click_image(btn, confidence=0.7):
                time.sleep(self.config["delays"]["long_wait"])
                self.click_image("collect_button")
                time.sleep(0.5)
                self.click_image("confirm_button")

        self.click_image("close_button")
        log.info("✓ تم تفقد الأحداث اليومية")
        return True

    def full_routine(self):
        log.info("\n" + "=" * 50)
        log.info("بدء الجولة الروتينية")
        log.info("=" * 50)

        tasks_status = {}

        if self.config["tasks"]["collect_resources"]:
            tasks_status["جمع الموارد"] = self.collect_resources()

        time.sleep(self.config["delays"]["between_actions"])

        if self.config["tasks"]["train_troops"]:
            tasks_status["تدريب الجنود"] = self.train_troops()

        time.sleep(self.config["delays"]["between_actions"])

        if self.config["tasks"]["attack_bosses"]:
            tasks_status["هجوم الزعماء"] = self.attack_boss()

        time.sleep(self.config["delays"]["between_actions"])

        if self.config["tasks"]["daily_events"]:
            tasks_status["الأحداث اليومية"] = self.daily_events()

        log.info("--- ملخص الجولة ---")
        for task, status in tasks_status.items():
            icon = "✓" if status else "✗"
            log.info(f"  {icon} {task}")
        log.info("=" * 50 + "\n")

    def start_auto_mode(self):
        log.info("بدء التشغيل التلقائي...")
        log.info("F6 ← إيقاف مؤقت")
        log.info("F9 ← إيقاف كامل")
        log.info(f"الوقت بين الجولات: {self.config['delays']['loop_interval']} ثانية")

        # سجل هوت كي
        try:
            import keyboard as kb
            kb.add_hotkey("F6", self.toggle_pause)
            kb.add_hotkey("F9", self.stop)
        except ImportError:
            log.warning("مكتبة keyboard غير متاحة. مش هتقدر تستخدم F6/F9")

        time.sleep(3)
        while self.running:
            self.paused.wait()
            self.full_routine()
            log.info(f"انتظار {self.config['delays']['loop_interval']} ثانية للجولة الجاية...")
            time.sleep(self.config["delays"]["loop_interval"])

    def toggle_pause(self):
        if self.paused.is_set():
            self.paused.clear()
            log.info("⏸ تم الإيقاف المؤقت")
        else:
            self.paused.set()
            log.info("▶ تم الاستئناف")

    def stop(self):
        log.info("⏹ تم إيقاف البوت")
        self.running = False
        self.paused.set()


# ======================== نقطة الدخول ========================

def main():
    parser = argparse.ArgumentParser(description="بوت أتمتة لعبة الفاتحون")
    parser.add_argument("--mode", choices=["train", "auto", "capture"], default="auto",
                        help="train = تصوير العناصر, auto = تشغيل تلقائي, capture = تصوير عنصر واحد")
    parser.add_argument("--element", type=str, default="",
                        help="اسم العنصر للتصوير (في وضع capture)")
    args = parser.parse_args()

    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    os.makedirs(LOGS_DIR, exist_ok=True)

    bot = Fate7oonBot()

    if args.mode == "train":
        bot.train_mode()
    elif args.mode == "capture":
        if args.element:
            bot.capture_template(args.element)
        else:
            log.error("لازم تحدد --element لاستخدام وضع capture")
    else:
        # auto mode - wait a few seconds then start
        print("Starting in 5 seconds... get the game ready")
        time.sleep(5)
        bot.start_auto_mode()


if __name__ == "__main__":
    main()
