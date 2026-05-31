# bots/fate7oon/ai_analyzer.py
# -*- coding: utf-8 -*-

import base64
import io
import json
import logging
import os
import time
from pathlib import Path
from typing import Optional
from PIL import Image
from models import ScreenAnalysis, DetectedElement, GameState, Action

log = logging.getLogger("Fate7oonBot.AIAnalyzer")

BASE_DIR = Path(__file__).parent
AI_CACHE_DIR = BASE_DIR / "data" / "ai_cache"

SYSTEM_PROMPT = """أنت محلل شاشة ألعاب خبير. حلل صورة الشاشة من لعبة استراتيجية.
أعد تحليل JSON بالصيغة التالية فقط (بدون markdown):
{
  "state": "village|world_map|battle|menu|event|unknown",
  "description": "وصف قصير للشاشة بالعربية",
  "elements": [{"name": "اسم العنصر", "type": "button|icon|text|panel", "x": 0, "y": 0, "width": 0, "height": 0, "confidence": 0.0}],
  "resources": {"wood": 0, "gold": 0, "food": 0, "iron": 0},
  "alerts": ["تنبيه 1"],
  "can_proceed": true,
  "recommended_action": "إجراء مقترح"
}"""


class AIAnalyzer:
    def __init__(self, provider: str = "openai", api_key: str = None):
        self.provider = provider
        self.api_key = api_key or os.getenv("FATE7OON_AI_KEY") or os.getenv("OPENAI_API_KEY")
        self._client = None
        self._cache = {}
        self.cache_ttl = 60
        self.last_request_time = 0
        self.min_interval = 3.0
        AI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._init_client()

    def _init_client(self):
        if self.provider == "openai" and self.api_key:
            try:
                from openai import OpenAI
                self._client = OpenAI(api_key=self.api_key)
            except ImportError:
                log.warning("openai library not installed")
        elif self.provider == "anthropic" and self.api_key:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                log.warning("anthropic library not installed")

    @property
    def is_available(self) -> bool:
        return self._client is not None and bool(self.api_key)

    def _encode_image(self, image, max_size=(1024, 768)):
        if image.mode != "RGB":
            image = image.convert("RGB")
        image.thumbnail(max_size, Image.LANCZOS)
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=70)
        return base64.b64encode(buf.getvalue()).decode("utf-8")

    def _get_cache_key(self, image):
        import hashlib
        thumb = image.copy()
        thumb.thumbnail((100, 75))
        return hashlib.md5(thumb.tobytes()).hexdigest()

    def _check_cache(self, key):
        if key in self._cache:
            entry = self._cache[key]
            if time.time() - entry["time"] < self.cache_ttl:
                return entry["data"]
        cache_path = AI_CACHE_DIR / f"{key}.json"
        if cache_path.exists():
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._cache[key] = {"data": data, "time": time.time()}
                return data
            except Exception:
                pass
        return None

    def _save_cache(self, key, data):
        self._cache[key] = {"data": data, "time": time.time()}
        cache_path = AI_CACHE_DIR / f"{key}.json"
        try:
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass

    def analyze_screen(self, screenshot, force=False):
        if not self.is_available:
            return ScreenAnalysis(state="unknown", alerts=["AI not configured"])

        cache_key = self._get_cache_key(screenshot)
        if not force:
            cached = self._check_cache(cache_key)
            if cached:
                return ScreenAnalysis(**cached)

        elapsed = time.time() - self.last_request_time
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)

        try:
            b64_image = self._encode_image(screenshot)
            result = self._call_llm(b64_image)
            self.last_request_time = time.time()

            if result:
                analysis = ScreenAnalysis(**result)
                self._save_cache(cache_key, result)
                return analysis
        except Exception as e:
            log.error(f"AI analysis failed: {e}")

        return ScreenAnalysis(state="unknown", alerts=["Analysis failed"])

    def _call_llm(self, b64_image):
        if self.provider == "openai":
            return self._call_openai(b64_image)
        elif self.provider == "anthropic":
            return self._call_anthropic(b64_image)
        return None

    def _call_openai(self, b64_image):
        try:
            response = self._client.chat.completions.create(
                model="gpt-4o",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": SYSTEM_PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}", "detail": "low"}}
                    ]
                }],
                response_format={"type": "json_object"},
                max_tokens=500
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            log.error(f"OpenAI call failed: {e}")
            return None

    def _call_anthropic(self, b64_image):
        try:
            response = self._client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=500,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": SYSTEM_PROMPT},
                        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64_image}}
                    ]
                }]
            )
            text = response.content[0].text
            if "{" in text:
                json_str = text[text.index("{"):text.rindex("}")+1]
                return json.loads(json_str)
            return None
        except Exception as e:
            log.error(f"Anthropic call failed: {e}")
            return None

    def detect_state(self, screenshot):
        analysis = self.analyze_screen(screenshot)
        return GameState(
            screen_name=analysis.state,
            description=getattr(analysis, 'description', ''),
            can_proceed=analysis.state != "unknown",
            recommended_action=getattr(analysis, 'recommended_action', '')
        )

    def find_element(self, screenshot, element_name):
        analysis = self.analyze_screen(screenshot)
        for el in analysis.elements:
            if element_name in el.name.lower():
                return el
        return None

    def suggest_action(self, screenshot, context=""):
        analysis = self.analyze_screen(screenshot)
        action_str = getattr(analysis, 'recommended_action', '')
        return Action(
            type="click",
            target=action_str,
            params={"context": context}
        )
