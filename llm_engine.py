"""
LLM Engine (Qwen2.5-3B-Instruct):
- Generates cybersecurity narration script + 5 visual scene prompts
- Viral Hook Critic: scores first 3-second hook (1-10) and auto-rewrites if < 8
- Platform-Specific AI Copywriter (YouTube, Instagram/FB, LinkedIn, X)
- Cybersecurity Policy Guard: appends defensive/educational disclaimer
"""

from __future__ import annotations

import json
import re
from typing import Any

from core import load_config
from core.memory_utils import flush_gpu


def _extract_json(text: str) -> dict[str, Any]:
    """Extract the first valid JSON object from LLM output."""
    text = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def apply_policy_guard(metadata: dict[str, Any], disclaimer: str) -> dict[str, Any]:
    """Ensure every platform description carries the defensive awareness disclaimer."""
    for section in ("youtube", "instagram", "linkedin", "x"):
        block = metadata.get(section)
        if not isinstance(block, dict):
            continue
        for key in ("description", "caption", "post"):
            if key in block and isinstance(block[key], str):
                if disclaimer.lower() not in block[key].lower():
                    sep = "\n\n" if section != "x" else " "
                    block[key] = f"{block[key].rstrip()}{sep}{disclaimer}"
    return metadata


def _build_fallback_bundle(topic: str, video_format: str, language: str, disclaimer: str) -> dict[str, Any]:
    """Deterministic fallback when running without local LLM weights (e.g., dry-run tests)."""
    short_title = f"How {topic} Actually Works"[:60]
    hook = f"One wrong click and {topic} can compromise an entire network in seconds."
    script = (
        f"{hook} "
        f"Here is what security analysts see behind the scenes of {topic}. "
        f"Attackers exploit predictable misconfigurations and human trust rather than movie-style magic. "
        f"First, they map exposed entry points. Next, they escalate privileges quietly. "
        f"To defend yourself, enforce multi-factor authentication, patch systems fast, and monitor unusual logins. "
        f"Follow for daily defensive cybersecurity breakdowns."
    )
    bundle = {
        "hook": hook,
        "hook_score": 8,
        "script": script,
        "thumbnail_title": topic.upper()[:28],
        "scenes": [
            f"Dark glowing cybersecurity operations center analyzing {topic}, neon cyan monitors",
            f"Close-up of encrypted network traffic nodes and firewall shield for {topic}",
            f"Hooded silhouette behind translucent digital code streams representing {topic} threat",
            f"Security analyst dashboard flagging red alert intrusion vectors for {topic}",
            f"Glowing padlock and cyber defense fortress protecting cloud servers from {topic}",
        ],
        "youtube": {
            "title": f"{short_title} | Cybersecurity Explained",
            "description": f"Deep-dive defensive breakdown of {topic} and how to protect your systems.\n\n{disclaimer}",
            "tags": [
                "cybersecurity", "infosec", "ethicalhacking", "cyberdefense", "technews",
                "securityawareness", "databreach", "networksecurity", "malware", "hackingexplained",
                "blueteam", "soc", "privacy", "cyberthreats", "shorts",
            ],
            "pinned_comment": f"Have you ever encountered {topic}? Share your defense tips below!",
        },
        "instagram": {
            "caption": (
                f"{hook}\n\nSave this reel to stay ahead of {topic}.\n\n"
                f"#cybersecurity #infosec #cyberdefense #ethicalhacking #techreels "
                f"#securityawareness #blueteam #privacy #hacking #cybersafety\n\n{disclaimer}"
            ),
        },
        "linkedin": {
            "post": (
                f"Understanding {topic} is essential for modern defenders.\n\n"
                f"Key takeaways:\n"
                f"- Attackers prioritize misconfigurations and identity gaps\n"
                f"- MFA, rapid patching, and anomaly monitoring block most chains\n\n"
                f"#CyberSecurity #InfoSec #BlueTeam #RiskManagement #CyberAwareness\n\n{disclaimer}"
            ),
        },
        "x": {
            "post": f"{hook[:180]} #CyberSecurity #InfoSec",
        },
        "language": language,
        "format": video_format,
    }
    return apply_policy_guard(bundle, disclaimer)


class LLMEngine:
    """Lazy-loaded Qwen2.5-3B-Instruct engine with automatic VRAM cleanup."""

    def __init__(self, config: dict | None = None):
        self.config = config or load_config()
        self.llm_cfg = self.config["llm"]
        self.disclaimer = self.config["project"]["policy_disclaimer"]

    def _chat(self, tokenizer, model, system_prompt: str, user_prompt: str, max_new_tokens: int) -> str:
        import torch

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer([prompt], return_tensors="pt").to(model.device)
        with torch.no_grad():
            outputs = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=True,
                temperature=self.llm_cfg.get("temperature", 0.7),
                top_p=0.9,
            )
        gen_ids = outputs[0][inputs["input_ids"].shape[1] :]
        return tokenizer.decode(gen_ids, skip_special_tokens=True).strip()

    def generate_content_bundle(
        self,
        topic: str,
        video_format: str = "9:16",
        language: str = "English",
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Generate script, run Viral Hook Critic, and build multi-platform copy."""
        if dry_run:
            return _build_fallback_bundle(topic, video_format, language, self.disclaimer)

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        model_id = self.llm_cfg["model_id"]
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        device_map = "auto" if torch.cuda.is_available() else None

        tokenizer = AutoTokenizer.from_pretrained(model_id)
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            torch_dtype=dtype,
            device_map=device_map,
        )

        try:
            length_hint = "45-55 seconds (~115 words)" if video_format == "9:16" else "90-120 seconds (~240 words)"
            lang_instruction = (
                "Write the narration script and captions in natural spoken Hindi (Devanagari script), "
                "keeping technical terms clear, and keep visual scene prompts in English."
                if language.lower().startswith("hi")
                else "Write everything in crisp, punchy English."
            )

            system_prompt = (
                "You are an expert cybersecurity content strategist and defensive awareness educator. "
                "Always output STRICT valid JSON with no extra commentary."
            )
            user_prompt = f"""
Create a complete faceless cybersecurity video production bundle for the topic: "{topic}".
Target format: {video_format} ({length_hint}).
{lang_instruction}

Return ONLY a valid JSON object with this exact schema:
{{
  "hook": "Opening 3-second scroll-stopping hook sentence",
  "script": "Full narration script starting with the hook, clear educational & defensive focus",
  "thumbnail_title": "3-5 punchy uppercase words for thumbnail",
  "scenes": ["scene 1 image prompt", "scene 2", "scene 3", "scene 4", "scene 5"],
  "youtube": {{
    "title": "SEO title under 70 chars",
    "description": "Engaging SEO description",
    "tags": ["15 relevant tags"],
    "pinned_comment": "Engagement question for viewers"
  }},
  "instagram": {{
    "caption": "Punchy Reels hook + 12 cybersecurity hashtags"
  }},
  "linkedin": {{
    "post": "Thought-leadership post with 3 defensive bullet takeaways + 5 niche hashtags"
  }},
  "x": {{
    "post": "Viral 240-char post + thread starter"
  }}
}}
"""
            raw = self._chat(tokenizer, model, system_prompt, user_prompt, self.llm_cfg.get("max_new_tokens", 1400))
            try:
                bundle = _extract_json(raw)
            except Exception:
                bundle = _build_fallback_bundle(topic, video_format, language, self.disclaimer)

            # Viral Hook Critic loop (score 1-10, auto-rewrite if < min_hook_score)
            min_score = int(self.llm_cfg.get("min_hook_score", 8))
            max_retries = int(self.llm_cfg.get("max_hook_retries", 2))
            current_hook = bundle.get("hook", "")
            hook_score = 8

            for _ in range(max_retries):
                critic_prompt = (
                    f'Rate this 3-second cybersecurity video hook from 1 to 10 for viewer retention:\n'
                    f'"{current_hook}"\n'
                    f'If score < {min_score}, provide a stronger rewritten hook.\n'
                    f'Return ONLY JSON: {{"score": <int 1-10>, "rewritten_hook": "<string>"}}'
                )
                critic_raw = self._chat(tokenizer, model, system_prompt, critic_prompt, 220)
                try:
                    critic_data = _extract_json(critic_raw)
                    hook_score = int(critic_data.get("score", 8))
                    if hook_score >= min_score:
                        break
                    rewritten = critic_data.get("rewritten_hook", "").strip()
                    if rewritten:
                        if current_hook and current_hook in bundle.get("script", ""):
                            bundle["script"] = bundle["script"].replace(current_hook, rewritten, 1)
                        else:
                            bundle["script"] = f"{rewritten} {bundle.get('script', '')}".strip()
                        current_hook = rewritten
                        bundle["hook"] = rewritten
                except Exception:
                    break

            bundle["hook_score"] = hook_score
            bundle["language"] = language
            bundle["format"] = video_format
            return apply_policy_guard(bundle, self.disclaimer)
        finally:
            del model
            del tokenizer
            flush_gpu()
