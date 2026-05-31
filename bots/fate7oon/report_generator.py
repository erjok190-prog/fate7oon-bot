# bots/fate7oon/report_generator.py
# -*- coding: utf-8 -*-

import csv
import io
import json
from datetime import datetime, date, timedelta
from database import Database


class ReportGenerator:
    def __init__(self, db: Database):
        self.db = db

    def _format_resources(self, resources):
        names = {"wood": "🪵 خشب", "gold": "🪙 ذهب", "food": "🍖 طعام", "iron": "🔩 حديد"}
        parts = []
        for k, v in resources.items():
            name = names.get(k, k)
            parts.append(f"{name}: {v:,}")
        return "\n".join(parts) if parts else "  (لا يوجد)"

    def session_summary(self, session_id):
        data = self.db.get_session_summary(session_id)
        if not data:
            return "الجلسة غير موجودة"
        session = data["session"]
        start = session["start_time"][:19] if session["start_time"] else "?"
        end = session["end_time"][:19] if session.get("end_time") else "لم تنته"
        status = session["status"]
        lines = [
            f"📋 *ملخص الجلسة #{session_id}*",
            f"🕐 {start} → {end}",
            f"📊 الحالة: {status}",
            "",
            "*الموارد المجموعة:*",
            self._format_resources({r["resource_type"]: r["amount"] for r in data.get("resources", [])}),
        ]
        battles = data.get("battles", [])
        if battles:
            lines.append(f"\n*المعارك:* {len(battles)}")
            for b in battles[:5]:
                icon = "✅" if b["result"] == "victory" else "❌"
                lines.append(f"  {icon} {b['boss_name']}: {b['rewards']}")
        return "\n".join(lines)

    def daily_report(self, account_id, target_date=None):
        if target_date is None:
            target_date = date.today()
        stats = self.db.get_daily_stats(account_id, target_date)
        account = self.db.get_account(account_id)
        name = account.name if account else f"ID {account_id}"
        lines = [
            f"📊 *تقرير يومي*",
            f"👤 {name}",
            f"📅 {target_date.isoformat()}",
            "",
            f"*الجلسات:* {stats['sessions']}",
            f"*الموارد:*\n{self._format_resources(stats.get('resources', {}))}",
        ]
        battles = stats.get("battles", 0)
        if battles:
            lines.append(f"\n*المعارك:* {battles}")
        events = stats.get("events", 0)
        if events:
            lines.append(f"*الأحداث:* {events}")
        return "\n".join(lines)

    def weekly_report(self, account_id):
        account = self.db.get_account(account_id)
        name = account.name if account else f"ID {account_id}"
        lines = [f"📊 *تقرير أسبوعي*\n👤 {name}\n"]
        total_resources = {}
        total_battles = 0
        total_sessions = 0
        for i in range(6, -1, -1):
            d = date.today() - timedelta(days=i)
            stats = self.db.get_daily_stats(account_id, d)
            total_sessions += stats["sessions"]
            for rtype, amount in stats.get("resources", {}).items():
                total_resources[rtype] = total_resources.get(rtype, 0) + amount
            total_battles += stats.get("battles", 0)
        lines.append(f"📅 آخر 7 أيام:")
        lines.append(f"• جلسات: {total_sessions}")
        lines.append(f"• معارك: {total_battles}")
        lines.append(f"• الموارد:\n{self._format_resources(total_resources)}")
        return "\n".join(lines)

    def export_csv(self, account_id, days=7):
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["التاريخ", "الجلسات", "خشب", "ذهب", "طعام", "حديد", "معارك"])
        for i in range(days - 1, -1, -1):
            d = date.today() - timedelta(days=i)
            stats = self.db.get_daily_stats(account_id, d)
            res = stats.get("resources", {})
            writer.writerow([
                d.isoformat(),
                stats["sessions"],
                res.get("wood", 0),
                res.get("gold", 0),
                res.get("food", 0),
                res.get("iron", 0),
                stats.get("battles", 0),
            ])
        return output.getvalue()

    def json_report(self, account_id, days=7):
        data = []
        for i in range(days - 1, -1, -1):
            d = date.today() - timedelta(days=i)
            stats = self.db.get_daily_stats(account_id, d)
            data.append({"date": d.isoformat(), **stats})
        return json.dumps(data, ensure_ascii=False, indent=2)
