"""Concurrent multi-language Gemini 2.5 Flash TTS + Edge-TTS fallback, -14 LUFS mastering & Mutagen sync."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import subprocess
import tempfile
import threading
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import edge_tts
from mutagen.mp3 import MP3

from app.ai.schema import LessonPlan
from app.config import find_ffmpeg, load_gemini_keys, silent_subprocess_kwargs

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-preview-tts"
TURN_PAUSE_SEC = 0.45
AUDIO_FILTER = "highpass=f=85,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,loudnorm=I=-14:TP=-1.0:LRA=7"

SUPPORTED_LANGUAGES = {
    "en": {"label": "English", "gemini_lang": "English", "teacher": "en-IN-NeerjaExpressiveNeural", "pip": "en-US-AnaNeural"},
    "hi": {"label": "Hindi", "gemini_lang": "Hindi", "teacher": "hi-IN-SwaraNeural", "pip": "hi-IN-MadhurNeural"},
    "mr": {"label": "Marathi", "gemini_lang": "Marathi", "teacher": "mr-IN-AarohiNeural", "pip": "mr-IN-ManoharNeural"},
    "ta": {"label": "Tamil", "gemini_lang": "Tamil", "teacher": "ta-IN-PallaviNeural", "pip": "ta-IN-ValluvarNeural"},
}

_COMMON_TWO = {"am", "an", "as", "at", "be", "by", "do", "go", "he", "hi", "if", "in", "is", "it", "me", "my", "no", "of", "oh", "ok", "on", "or", "so", "to", "up", "us", "we"}


def math_to_spoken(text: str, lang: str = "en") -> str:
    """Convert mathematical notation into clear speech while leaving captions untouched."""
    s = (text or "").strip().replace("$", "")
    if lang != "en":
        # Non-English turns are already translated from spoken English; avoid injecting English words
        return re.sub(r"\s+", " ", s.replace("^", " ").replace("\\", " ")).strip()
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"\1 over \2", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"square root of \1", s)
    s = re.sub(r"\bsqrt\(([^()]+)\)", r"square root of \1", s)
    for cmd, w in ((r"\\pi\b", "pi"), (r"\\theta\b", "theta"), (r"\\alpha\b", "alpha"), (r"\\beta\b", "beta"), (r"\\Delta\b", "delta"), (r"\\cdot\b", " times "), (r"\\times\b", " times ")):
        s = re.sub(cmd, w, s)
    s = re.sub(r"\\text\{([^{}]+)\}", r"\1", s).replace("\\", " ")

    if lang == "en":
        for frac, word in ((r"\(?\b1\s*/\s*2\b\)?", " one half "), (r"\(?\b1\s*/\s*3\b\)?", " one third "), (r"\(?\b1\s*/\s*4\b\)?", " one quarter "), (r"\(?\b3\s*/\s*4\b\)?", " three quarters ")):
            s = re.sub(frac, word, s)
    s = re.sub(r"([A-Za-z0-9\)])\s*\^\s*2\b", r"\1 squared", s)
    s = re.sub(r"([A-Za-z0-9\)])\s*\^\s*3\b", r"\1 cubed", s)
    s = re.sub(r"([A-Za-z0-9\)])\s*\^\s*\{?([A-Za-z0-9+\-]+)\}?", r"\1 to the power \2", s)
    s = s.replace("^", " to the power ")
    s = re.sub(r"\b([A-Za-z])_\{?([0-9]+)\}?", r"\1 sub \2", s)

    split_pair = lambda p: f"{p[0]} times {p[1]}"
    s = re.sub(r"(\d|one half|one third|one quarter|\))\s*([a-z]{2})\b", lambda m: f"{m.group(1)} times {split_pair(m.group(2))}" if m.group(2) not in _COMMON_TWO else m.group(0), s)
    s = re.sub(r"\b([a-z]{2})(?=\s*[=+\-*/])", lambda m: split_pair(m.group(1)) if m.group(1) not in _COMMON_TWO else m.group(0), s)
    s = re.sub(r"([=+\-*/]\s*)([a-z]{2})\b", lambda m: f"{m.group(1)}{split_pair(m.group(2))}" if m.group(2) not in _COMMON_TWO else m.group(0), s)
    s = re.sub(r"\b([a-zA-Z])\((x|t|n)\)", r"\1 of \2", s)

    for sym, op in (("<=", " is less than or equal to "), (">=", " is greater than or equal to "), ("!=", " is not equal to "), ("=>", " implies "), ("->", " goes to "), ("=", " equals "), ("+", " plus "), ("*", " times ")):
        s = s.replace(sym, op)
    s = re.sub(r"(?<=\w)\s*/\s*(?=\w)", " divided by ", s)
    s = re.sub(r"\b(\d+)-(\d+)-(\d+)\b", r"\1, \2, \3", s)
    s = re.sub(r"(?<!-\d)(?<=\d)\s*-\s*(?=\d(?!-))", " minus ", s)
    # Capitalize single-letter variables in math contexts so TTS/translators don't treat 'a' as the article "a"
    s = re.sub(
        r"\b([a-z])\b(?=\s+(?:squared|cubed|to the power|sub|equals|plus|minus|times|divided by|over|implies|goes to|is less|is greater|is not)\b)",
        lambda m: m.group(1).upper(),
        s,
    )
    s = re.sub(
        r"\b(equals|plus|minus|times|divided by|over|implies|goes to|of)\s+([a-z])\b",
        lambda m: f"{m.group(1)} {m.group(2).upper()}",
        s,
    )
    # Add natural sentence breaks between comma-separated variable assignments (e.g. "A = 5, B = 7")
    s = re.sub(r",\s+(?=[A-Za-z0-9]+\s+equals\b)", ". ", s)
    return re.sub(r"\s+", " ", s).strip()


def sanitize_subtitle_text(caption: str, speaker: str = "teacher", lang: str = "en") -> str:
    """Produce clean, readable subtitles keeping natural punctuation while stripping raw math markup."""
    spoken_form = math_to_spoken(caption or "", lang=lang)
    # Strip raw LaTeX/formatting symbols while preserving natural punctuation (.,?!'-:;) and Unicode matras
    cleaned = re.sub(r"[\\^_{}$\[\]*~`|<>]+", " ", spoken_form)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if speaker == "pip" and cleaned:
        return f"Pip: {cleaned}"
    return cleaned


def _write_pcm_as_wav(raw_bytes: bytes, mime_type: str, out_wav: Path) -> None:
    if raw_bytes[:4] == b"RIFF":
        out_wav.write_bytes(raw_bytes)
        return
    rate = 24000
    for part in mime_type.split(";"):
        if part.strip().startswith("rate="):
            try:
                rate = int(part.strip().split("=", 1)[1])
            except ValueError:
                pass
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(rate); wf.writeframes(raw_bytes)


def _ffmpeg_master(src: Path, dst: Path, ffmpeg_bin: str) -> None:
    cmd = [ffmpeg_bin, "-y", "-loglevel", "error", "-nostats", "-i", str(src), "-af", AUDIO_FILTER, "-ar", "48000", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(dst)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **silent_subprocess_kwargs())


class _GeminiKeyPool:
    def __init__(self, key_entries: List[Tuple[str, str]]) -> None:
        self._lock, self._bad, self._clients, self._types = threading.Lock(), set(), [], None
        if key_entries:
            try:
                from google import genai
                from google.genai import types
                self._clients = [(k, genai.Client(api_key=v, http_options={"api_version": "v1beta"})) for k, v in key_entries]
                self._types = types
            except ImportError:
                pass

    @property
    def available(self) -> bool:
        return bool(self._clients and self._types)

    def synthesize_wav(self, text: str, speaker: str, lang: str, out_wav: Path, start_idx: int = 0) -> bool:
        if not self.available:
            return False
        lang_name = SUPPORTED_LANGUAGES.get(lang, SUPPORTED_LANGUAGES["en"])["gemini_lang"]
        voice = "Leda" if speaker == "pip" else "Kore"
        role = "curious student asking a question" if speaker == "pip" else "engaging STEM teacher"
        tone = "brightly and curiously" if speaker == "pip" else "warmly and crisply"
        if lang == "en":
            directive = (
                f"Speak strictly in clear, neutral English (never switch to Spanish or any other language), {tone}, "
                f"at a steady unhurried pace with clear pauses at commas and periods, pronouncing single letters "
                f"(a, b, c, x, y) by their English names, like a {role}:"
            )
        else:
            directive = f"Speak {tone} at a steady unhurried pace in {lang_name} like a {role}:"
        with self._lock:
            n = len(self._clients)
            off = start_idx % n if n else 0
            ordered = [(k, c) for k, c in (self._clients[off:] + self._clients[:off]) if k not in self._bad]

        for key_name, client in ordered:
            try:
                resp = client.models.generate_content(
                    model=DEFAULT_GEMINI_MODEL,
                    contents=f"{directive}\n\n{text}",
                    config=self._types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=self._types.SpeechConfig(
                            voice_config=self._types.VoiceConfig(prebuilt_voice_config=self._types.PrebuiltVoiceConfig(voice_name=voice))
                        ),
                    ),
                )
                inline = resp.candidates[0].content.parts[0].inline_data
                raw = base64.b64decode(inline.data) if isinstance(inline.data, str) else inline.data
                _write_pcm_as_wav(raw, getattr(inline, "mime_type", "") or "audio/L16;rate=24000", out_wav)
                if out_wav.exists() and out_wav.stat().st_size > 200:
                    return True
            except Exception as exc:
                low = str(exc).lower()
                if any(t in low for t in ("401", "403", "api_key_invalid", "perday")):
                    with self._lock:
                        self._bad.add(key_name)
        return False


async def _synthesize_edge_mp3(text: str, speaker: str, lang: str, out_mp3: Path) -> bool:
    lcfg = SUPPORTED_LANGUAGES.get(lang, SUPPORTED_LANGUAGES["en"])
    voice = lcfg["pip"] if speaker == "pip" else lcfg["teacher"]
    rate, pitch = ("-4%", "+2Hz") if speaker == "pip" else ("-4%", "+0Hz")
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume="+15%").save(str(out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 200:
                return True
        except Exception:
            await asyncio.sleep(1.0 * (attempt + 1))
    return False


def _concat_scene_turns(turn_mp3s: List[Path], out_mp3: Path, ffmpeg_bin: str) -> None:
    """Concatenate scene turns with inter-turn pauses and master to -14 LUFS in a single ffmpeg pass."""
    if len(turn_mp3s) == 1:
        _ffmpeg_master(turn_mp3s[0], out_mp3, ffmpeg_bin)
        return
    cmd = [ffmpeg_bin, "-y", "-loglevel", "error", "-nostats"]
    for clip in turn_mp3s:
        cmd.extend(["-i", str(clip)])
    filters = []
    streams = []
    for idx in range(len(turn_mp3s)):
        if idx < len(turn_mp3s) - 1:
            filters.append(f"[{idx}:a]apad=pad_dur={TURN_PAUSE_SEC}[a{idx}]")
            streams.append(f"[a{idx}]")
        else:
            streams.append(f"[{idx}:a]")
    filters.append(f"{''.join(streams)}concat=n={len(turn_mp3s)}:v=0:a=1[joined]")
    filters.append(f"[joined]{AUDIO_FILTER}[out]")
    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[out]", "-ar", "48000", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3),
    ])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **silent_subprocess_kwargs())


def _fmt_ts(seconds: float, sep: str) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hrs, rem = divmod(ms, 3600000); mins, rem = divmod(rem, 60000); secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}{sep}{ms:03d}"


async def synthesize_multilang_audio(
    plan: LessonPlan,
    lang_turns_map: Dict[str, Dict[str, List[Dict[str, str]]]],
    audio_dir: Path,
    tts_engine: str = "auto",
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> Dict[str, Any]:
    """Synthesize selected languages concurrently and compute max per-scene durations for shared visuals."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_ffmpeg()
    pool = _GeminiKeyPool(load_gemini_keys() if tts_engine in ("auto", "gemini") else [])

    # Flatten (lang, scene_idx, turn_idx, scene_id, turn_dict)
    flat = [
        (lang, s_i, t_i, sc.id, t_dict)
        for lang, sc_map in lang_turns_map.items()
        for s_i, sc in enumerate(plan.scenes)
        for t_i, t_dict in enumerate(sc_map[sc.id])
    ]
    total_turns, done_turns, lock, sem = max(1, len(flat)), 0, asyncio.Lock(), asyncio.Semaphore(4)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        async def _run_turn(flat_i: int, lang: str, s_i: int, t_i: int, sid: str, turn: Dict[str, str]) -> Tuple[str, int, int, Path, float]:
            nonlocal done_turns
            out = tmp / f"{lang}_s{s_i}_t{t_i}.mp3"
            spoken = math_to_spoken(turn["spoken"], lang=lang)
            spk = turn.get("speaker", "teacher")
            async with sem:
                ok = False
                if tts_engine in ("auto", "gemini") and pool.available:
                    wav = tmp / f"{lang}_s{s_i}_t{t_i}.wav"
                    ok = await asyncio.to_thread(pool.synthesize_wav, spoken, spk, lang, wav, flat_i)
                    if ok:
                        await asyncio.to_thread(_ffmpeg_master, wav, out, ffmpeg_bin)
                if not ok:
                    edge = tmp / f"{lang}_s{s_i}_t{t_i}.edge.mp3"
                    ok = await _synthesize_edge_mp3(spoken, spk, lang, edge)
                    if ok:
                        await asyncio.to_thread(_ffmpeg_master, edge, out, ffmpeg_bin)
                if not ok:
                    raise RuntimeError(f"Both Gemini TTS and Edge-TTS failed ({lang}) on {sid} turn {t_i}.")
                dur = float(MP3(str(out)).info.length)
                async with lock:
                    done_turns += 1
                    if on_progress:
                        on_progress(done_turns, total_turns, f"Voice [{lang.upper()}] {done_turns}/{total_turns}")
                return lang, s_i, t_i, out, dur

        res = await asyncio.gather(*(_run_turn(i, lg, s_i, t_i, sid, trn) for i, (lg, s_i, t_i, sid, trn) in enumerate(flat)))
        per_lang_scene: Dict[str, Dict[int, Dict[int, Tuple[Path, float]]]] = {}
        for lg, s_i, t_i, p, d in res:
            per_lang_scene.setdefault(lg, {}).setdefault(s_i, {})[t_i] = (p, d)

        async def _stitch(lg: str, s_i: int, sc: Any) -> Tuple[str, int, Path, float]:
            mp3 = audio_dir / f"audio_{lg}_{s_i:02d}_{sc.id}.mp3"
            await asyncio.to_thread(_concat_scene_turns, [per_lang_scene[lg][s_i][t][0] for t in range(len(lang_turns_map[lg][sc.id]))], mp3, ffmpeg_bin)
            return lg, s_i, mp3, float(MP3(str(mp3)).info.length)

        stitched_list = await asyncio.gather(*(_stitch(lg, s_i, sc) for lg in lang_turns_map for s_i, sc in enumerate(plan.scenes)))
        stitched = {(lg, s_i): (mp3, dur) for lg, s_i, mp3, dur in stitched_list}

    # Unified visual scene durations = max audio duration across selected languages so 1 Manim render fits all
    unified_scene_durs = {
        sc.id: round(max(stitched[(lg, s_i)][1] for lg in lang_turns_map) + 0.25, 3)
        for s_i, sc in enumerate(plan.scenes)
    }

    by_lang: Dict[str, Any] = {}
    for lg, sc_map in lang_turns_map.items():
        srt_lines, vtt_lines, cursor, sub_idx, sc_meta = [], ["WEBVTT\n"], 0.0, 1, {}
        for s_i, sc in enumerate(plan.scenes):
            sc_mp3, sc_audio_dur = stitched[(lg, s_i)]
            sc_vis_dur = unified_scene_durs[sc.id]
            local_t = 0.0
            for t_i, trn in enumerate(sc_map[sc.id]):
                dur = per_lang_scene[lg][s_i][t_i][1]
                lbl = sanitize_subtitle_text(trn.get("caption") or trn.get("spoken") or "", trn.get("speaker", "teacher"), lg)
                srt_lines.append(f"{sub_idx}\n{_fmt_ts(cursor + local_t, ',')} --> {_fmt_ts(cursor + local_t + dur, ',')}\n{lbl}\n")
                vtt_lines.append(f"{_fmt_ts(cursor + local_t, '.')} --> {_fmt_ts(cursor + local_t + dur, '.')}\n{lbl}\n")
                sub_idx += 1
                local_t += dur + (TURN_PAUSE_SEC if t_i < len(sc_map[sc.id]) - 1 else 0.0)
            sc_meta[sc.id] = {"audio_file": sc_mp3.name, "audio_duration": round(sc_audio_dur, 3), "visual_duration": sc_vis_dur}
            cursor += sc_vis_dur

        srt_path, vtt_path = audio_dir / f"lesson_{lg}.srt", audio_dir / f"lesson_{lg}.vtt"
        srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
        vtt_path.write_text("\n".join(vtt_lines), encoding="utf-8")
        by_lang[lg] = {"total_duration": round(cursor, 3), "srt": srt_path.name, "vtt": vtt_path.name, "scenes": sc_meta}

    primary = next(iter(by_lang))
    timings = {
        "total_duration": by_lang[primary]["total_duration"],
        "tts_engine_used": "gemini+edge_fallback" if pool.available else "edge-tts",
        "scenes": {sid: {"duration": dur} for sid, dur in unified_scene_durs.items()},
        "languages": by_lang,
    }
    (audio_dir / "timings.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")
    return timings
