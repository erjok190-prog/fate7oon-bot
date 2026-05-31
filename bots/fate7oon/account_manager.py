# bots/fate7oon/account_manager.py
# -*- coding: utf-8 -*-

import json
import logging
from pathlib import Path
from typing import Optional
from database import Database
from models import Account

log = logging.getLogger("Fate7oonBot.AccountManager")

BASE_DIR = Path(__file__).parent
ACCOUNTS_CONFIG_FILE = BASE_DIR / "accounts_config.json"


class AccountManager:
    def __init__(self, db: Database):
        self.db = db
        self.current_account: Optional[Account] = None
        self._account_configs = {}
        self._load_configs()

    def _load_configs(self):
        if ACCOUNTS_CONFIG_FILE.exists():
            try:
                with open(ACCOUNTS_CONFIG_FILE, "r", encoding="utf-8") as f:
                    self._account_configs = json.load(f)
            except Exception as e:
                log.warning(f"فشل تحميل إعدادات الحسابات: {e}")

    def _save_configs(self):
        with open(ACCOUNTS_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self._account_configs, f, indent=4, ensure_ascii=False)

    def add_account(self, name: str, server: str = "", credentials: str = "") -> int:
        account_id = self.db.add_account(name, server, credentials)
        self._account_configs[str(account_id)] = {
            "enabled_tasks": ["collect_resources", "train_troops", "attack_bosses", "daily_events"],
            "cycle_interval": 300,
        }
        self._save_configs()
        log.info(f"تمت إضافة الحساب: {name} (ID: {account_id})")
        return account_id

    def remove_account(self, account_id: int) -> bool:
        self.db.delete_account(account_id)
        self._account_configs.pop(str(account_id), None)
        self._save_configs()
        if self.current_account and self.current_account.id == account_id:
            self.current_account = None
        return True

    def switch_to(self, account_id: int) -> bool:
        account = self.db.get_account(account_id)
        if account:
            self.current_account = account
            log.info(f"التبديل إلى الحساب: {account.name}")
            return True
        log.warning(f"الحساب ID {account_id} غير موجود")
        return False

    def get_all_accounts(self):
        return self.db.get_accounts()

    def get_active_accounts(self):
        return self.db.get_active_accounts()

    def get_account_config(self, account_id: int) -> dict:
        return self._account_configs.get(str(account_id), {})

    def update_account_config(self, account_id: int, config: dict):
        self._account_configs[str(account_id)] = config
        self._save_configs()

    def next_account(self) -> Optional[Account]:
        accounts = self.get_active_accounts()
        if not accounts:
            return None
        if not self.current_account:
            self.switch_to(accounts[0].id)
        else:
            idx = next((i for i, a in enumerate(accounts) if a.id == self.current_account.id), -1)
            next_idx = (idx + 1) % len(accounts)
            self.switch_to(accounts[next_idx].id)
        return self.current_account

    def run_cycle_for_all(self, bot_instance) -> dict:
        results = {}
        accounts = self.get_active_accounts()
        for account in accounts:
            self.switch_to(account.id)
            bot_instance.current_account_id = account.id
            bot_instance.current_session_id = bot_instance.db.start_session(account.id)
            try:
                bot_instance.full_routine()
                results[account.name] = "success"
            except Exception as e:
                log.error(f"خطأ في حساب {account.name}: {e}")
                results[account.name] = f"error: {e}"
            finally:
                bot_instance.db.end_session(bot_instance.current_session_id)
                bot_instance.current_session_id = None
        return results
