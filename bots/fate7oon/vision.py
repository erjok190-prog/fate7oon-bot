# bots/fate7oon/vision.py
# -*- coding: utf-8 -*-

import cv2
import numpy as np
import logging
from pathlib import Path
from typing import Optional

log = logging.getLogger("Fate7oonBot.Vision")

TEMPLATES_DIR = Path(__file__).parent / "templates"


class VisionEngine:
    def __init__(self, templates_dir=TEMPLATES_DIR):
        self.templates_dir = templates_dir
        self.templates = {}
        self.feature_matchers = {}
        self._load_templates()

    def _load_templates(self):
        self.templates_dir.mkdir(parents=True, exist_ok=True)
        for f in sorted(self.templates_dir.glob("*.png")):
            name = f.stem
            img = cv2.imread(str(f))
            if img is not None:
                if name not in self.templates:
                    self.templates[name] = []
                self.templates[name].append(img)

    def add_template(self, name, image):
        if name not in self.templates:
            self.templates[name] = []
        self.templates[name].append(image)
        path = self.templates_dir / f"{name}.png"
        cv2.imwrite(str(path), image)

    def find_multiscale(self, template_name, screenshot, confidence=0.7, scales=None):
        if template_name not in self.templates or not self.templates[template_name]:
            return []
        if scales is None:
            scales = [0.8, 0.9, 1.0, 1.1, 1.2]

        best_matches = []
        template = self.templates[template_name][0]
        h, w = template.shape[:2]

        for scale in scales:
            scaled_w = int(w * scale)
            scaled_h = int(h * scale)
            if scaled_w < 10 or scaled_h < 10:
                continue
            scaled_template = cv2.resize(template, (scaled_w, scaled_h))
            result = cv2.matchTemplate(screenshot, scaled_template, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            if max_val >= confidence:
                best_matches.append((max_loc[0], max_loc[1], scaled_w, scaled_h, max_val))

        best_matches.sort(key=lambda x: x[4], reverse=True)
        return best_matches

    def _get_feature_matcher(self, template_name, idx=0):
        cache_key = f"{template_name}_{idx}"
        if cache_key in self.feature_matchers:
            return self.feature_matchers[cache_key]
        if template_name not in self.templates or idx >= len(self.templates[template_name]):
            return None
        img = self.templates[template_name][idx]
        orb = cv2.ORB_create(nfeatures=1000)
        kp, des = orb.detectAndCompute(img, None)
        if des is None:
            return None
        self.feature_matchers[cache_key] = (kp, des, orb)
        return (kp, des, orb)

    def find_features(self, template_name, screenshot, confidence=0.5):
        feat = self._get_feature_matcher(template_name)
        if feat is None:
            return []
        kp_template, des_template, orb = feat
        kp_screen, des_screen = orb.detectAndCompute(screenshot, None)
        if des_screen is None or des_template is None:
            return []

        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        matches = bf.match(des_template, des_screen)
        matches = sorted(matches, key=lambda x: x.distance)

        if len(matches) < 4:
            return []

        good_matches = matches[:int(len(matches) * 0.3)]
        src_pts = np.float32([kp_template[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
        dst_pts = np.float32([kp_screen[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)

        matrix, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
        if matrix is None:
            return []

        h, w = self.templates[template_name][0].shape[:2]
        corners = np.float32([[0, 0], [0, h], [w, h], [w, 0]]).reshape(-1, 1, 2)
        transformed = cv2.perspectiveTransform(corners, matrix)
        x, y, w_new, h_new = cv2.boundingRect(transformed)

        match_ratio = len(good_matches) / max(len(kp_template), 1)
        if match_ratio >= confidence:
            return [(x, y, w_new, h_new, match_ratio)]
        return []

    def find_with_voting(self, template_name, screenshot, confidence=0.7):
        votes = []
        ms_matches = self.find_multiscale(template_name, screenshot, confidence * 0.9)
        votes.extend(ms_matches)
        fm_matches = self.find_features(template_name, screenshot, confidence * 0.6)
        votes.extend(fm_matches)

        if not votes:
            return None

        votes.sort(key=lambda x: x[4], reverse=True)
        return votes[0]

    @staticmethod
    def preprocess(image):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(blurred)
        return cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)

    def find_best(self, template_name, screenshot, use_preprocess=True, confidence=0.7):
        if use_preprocess:
            processed = self.preprocess(screenshot)
        else:
            processed = screenshot

        result = self.find_with_voting(template_name, processed, confidence)
        if result:
            x, y, w, h, conf = result
            center_x = x + w // 2
            center_y = y + h // 2
            return (center_x, center_y)
        return None
