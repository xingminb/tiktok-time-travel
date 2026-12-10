"""Image generation and vision QA providers.

`gemini` calls the Gemini API over REST. `fake` draws placeholder images and returns
known boxes, so the whole pipeline (and the review UI) can be exercised offline for free.
"""
from __future__ import annotations

import base64
import io
import json
import os
import random
import time

import requests
from PIL import Image, ImageDraw, PngImagePlugin

API = "https://generativelanguage.googleapis.com/v1beta"
RETRY_STATUS = {429, 500, 502, 503, 504}


class ProviderError(RuntimeError):
    pass


def box_from_2d(box_2d) -> list[float]:
    """Gemini box_2d [ymin, xmin, ymax, xmax] in 0-1000 -> [x, y, w, h] in 0-1."""
    ymin, xmin, ymax, xmax = [max(0.0, min(1000.0, float(v))) for v in box_2d]
    if xmax < xmin:
        xmin, xmax = xmax, xmin
    if ymax < ymin:
        ymin, ymax = ymax, ymin
    return [round(xmin / 1000, 4), round(ymin / 1000, 4),
            round((xmax - xmin) / 1000, 4), round((ymax - ymin) / 1000, 4)]


QA_INSTRUCTIONS = """You are checking an image for a spot-the-anachronism puzzle game set in {era}.
The image should contain exactly these modern objects:
{objects}

Return JSON with this shape:
{{
  "objects": [{{"id": "<id from the list>", "found": true/false, "confidence": 0.0-1.0,
               "box_2d": [ymin, xmin, ymax, xmax], "note": "<short>"}}],
  "unexpected": [{{"label": "<what it is>", "box_2d": [ymin, xmin, ymax, xmax]}}],
  "text_errors": ["<misspelled or garbled sign text>"],
  "single_photo": true/false,
  "issues": ["<anything else that would confuse players: object too small, cropped,
              ambiguous shape, distorted people>"]
}}
Rules:
- box_2d is normalized to 0-1000 and tightly encloses ONLY the object itself, never the
  person holding, wearing or riding it (earbuds: just the ear area; shoes: just the shoes;
  scooter: the scooter, not the rider).
- single_photo is false if the image is a collage, triptych, grid, split into panels, or
  contains several separate pictures; true for one continuous photograph.
- One entry per listed id, in the same order. found=false and box_2d=null if it is missing
  or does not clearly look like the description.
- "unexpected": any OTHER object that looks clearly modern for {era}, which a player might
  tap by mistake. Do not list these period-plausible items: {ambiguous}.
"""


class GeminiProvider:
    def __init__(self, image_model: str, qa_model: str, timeout: int = 240,
                 qa_thinking: str | None = None):
        self.image_model = image_model
        self.qa_model = qa_model
        self.qa_thinking = qa_thinking
        self.timeout = timeout
        # With a network secret configured, the session proxy swaps this placeholder for
        # the real key; locally, export GEMINI_API_KEY.
        self.key = os.environ.get("GEMINI_API_KEY") or "proxy-injected"

    def _post(self, model: str, body: dict) -> dict:
        url = f"{API}/models/{model}:generateContent"
        delay = 4.0
        for attempt in range(6):
            try:
                r = requests.post(url, json=body, timeout=self.timeout,
                                  headers={"x-goog-api-key": self.key})
            except requests.RequestException as e:  # dropped connection, timeout
                if attempt < 5:
                    time.sleep(delay + random.random())
                    delay *= 2
                    continue
                raise ProviderError(f"{model}: network error: {e}") from e
            if r.status_code == 200:
                return r.json()
            if r.status_code in RETRY_STATUS and attempt < 5:
                time.sleep(delay + random.random())
                delay *= 2
                continue
            raise ProviderError(f"{model}: HTTP {r.status_code}: {r.text[:500]}")
        raise ProviderError(f"{model}: gave up after retries")

    def list_models(self) -> list[dict]:
        r = requests.get(f"{API}/models", params={"pageSize": 1000}, timeout=60,
                         headers={"x-goog-api-key": self.key})
        if r.status_code != 200:
            raise ProviderError(f"list models: HTTP {r.status_code}: {r.text[:500]}")
        return r.json().get("models", [])

    def generate(self, prompt: str, aspect_ratio: str, image_size: str | None) -> tuple[bytes, str]:
        image_config = {"aspectRatio": aspect_ratio}
        if image_size:
            image_config["imageSize"] = image_size
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": image_config},
        }
        data = self._post(self.image_model, body)
        for cand in data.get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    return base64.b64decode(inline["data"]), inline.get("mimeType", "image/png")
        reason = data.get("promptFeedback") or [c.get("finishReason") for c in data.get("candidates", [])]
        raise ProviderError(f"no image returned ({reason})")

    def generate_music(self, prompt: str, model: str) -> tuple[bytes, str, str]:
        """Lyria: returns (audio bytes, mime type, lyrics/structure text). MP3 by default."""
        data = self._post(model, {"contents": [{"parts": [{"text": prompt}]}]})
        audio, mime, notes = None, "audio/mpeg", []
        for cand in data.get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    audio = base64.b64decode(inline["data"])
                    mime = inline.get("mimeType") or inline.get("mime_type") or mime
                elif part.get("text"):
                    notes.append(part["text"])
        if audio is None:
            reason = data.get("promptFeedback") or [c.get("finishReason") for c in data.get("candidates", [])]
            raise ProviderError(f"no audio returned ({reason})")
        return audio, mime, "\n".join(notes)

    def inspect(self, image: bytes, mime: str, era_label: str, objects: list[dict],
                ambiguous: list[str]) -> dict:
        listing = "\n".join(f"- id={o['id']}: {o['prompt']}" for o in objects)
        text = QA_INSTRUCTIONS.format(era=era_label, objects=listing,
                                      ambiguous="; ".join(ambiguous) or "none")
        body = {
            "contents": [{"parts": [
                {"inlineData": {"mimeType": mime, "data": base64.b64encode(image).decode()}},
                {"text": text},
            ]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }
        if self.qa_thinking:
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": self.qa_thinking}
        data = self._post(self.qa_model, body)
        try:
            raw = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(raw)
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            raise ProviderError(f"QA returned unparseable output: {e}") from e


class FakeProvider:
    """Offline stand-in: grey 'photos' with a labelled rectangle per object."""

    W, H = 768, 1024

    def __init__(self, *_, **__):
        self.image_model = "fake-image"
        self.qa_model = "fake-qa"

    def list_models(self):
        return [{"name": "models/fake-image"}, {"name": "models/fake-qa"}]

    def generate(self, prompt: str, aspect_ratio: str, image_size):
        rng = random.Random(prompt + str(time.time_ns()))
        img = Image.new("RGB", (self.W, self.H), (90, 90, 90))
        d = ImageDraw.Draw(img)
        for y in range(0, self.H, 8):
            g = 70 + int(60 * y / self.H)
            d.line([(0, y), (self.W, y)], fill=(g, g, g), width=8)
        n = sum(1 for line in prompt.splitlines() if line[:2].rstrip(".").isdigit())
        boxes = []
        for i in range(n):
            w, h = rng.uniform(0.12, 0.25), rng.uniform(0.08, 0.18)
            x, y = rng.uniform(0.02, 0.98 - w), rng.uniform(0.02, 0.98 - h)
            boxes.append([x, y, w, h])
            d.rectangle([x * self.W, y * self.H, (x + w) * self.W, (y + h) * self.H],
                        outline=(240, 240, 240), width=4)
            d.text((x * self.W + 8, y * self.H + 8), str(i + 1), fill=(255, 255, 255))
        meta = PngImagePlugin.PngInfo()
        meta.add_text("fake_boxes", json.dumps(boxes))
        buf = io.BytesIO()
        img.save(buf, "PNG", pnginfo=meta)
        return buf.getvalue(), "image/png"

    def generate_music(self, prompt: str, model: str) -> tuple[bytes, str, str]:
        """Two seconds of a quiet sine tone as WAV."""
        import math
        import struct
        import wave
        rate, buf = 22050, io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(2 * math.pi * 440 * i / rate)))
                                   for i in range(rate * 2)))
        return buf.getvalue(), "audio/wav", "fake"

    def inspect(self, image: bytes, mime: str, era_label: str, objects: list[dict], ambiguous):
        boxes = json.loads(getattr(Image.open(io.BytesIO(image)), "text", {}).get("fake_boxes", "[]"))
        out = []
        for i, o in enumerate(objects):
            if i < len(boxes):
                x, y, w, h = boxes[i]
                out.append({"id": o["id"], "found": True, "confidence": 0.9,
                            "box_2d": [y * 1000, x * 1000, (y + h) * 1000, (x + w) * 1000],
                            "note": "fake"})
            else:
                out.append({"id": o["id"], "found": False, "confidence": 0, "box_2d": None})
        return {"objects": out, "unexpected": [], "text_errors": [], "issues": [], "single_photo": True}


def make_provider(name: str, image_model: str, qa_model: str, qa_thinking: str | None = None):
    if name == "gemini":
        return GeminiProvider(image_model, qa_model, qa_thinking=qa_thinking)
    if name == "fake":
        return FakeProvider()
    raise ValueError(f"unknown provider '{name}'")
