"""Modular audio controller: one-time medicine voice + repeating bell chime until action."""

import asyncio
import math
import struct
import sys
import tempfile
import wave
from io import BytesIO
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

import flet_audio as fa

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore[assignment]

try:
    from services.local_voice import load_local_voice_by_key, save_local_voice
    from services.logger import log_debug
except ImportError:
    from frontend.services.local_voice import load_local_voice_by_key, save_local_voice
    from frontend.services.logger import log_debug


def _build_bell_wav_bytes() -> bytes:
    """Generate a pleasant double-chime ('ting-ting') 16-bit mono WAV in memory."""
    sample_rate = 22050
    total_secs = 0.75
    num_samples = int(sample_rate * total_secs)
    frames = bytearray()
    for i in range(num_samples):
        t = i / sample_rate
        val = 0.0
        # First chime at t=0.0s, second chime at t=0.22s
        for onset in (0.0, 0.22):
            dt = t - onset
            if dt >= 0.0:
                env = math.exp(-dt * 9.0)
                val += env * (
                    0.55 * math.sin(2 * math.pi * 1046.5 * dt)
                    + 0.30 * math.sin(2 * math.pi * 1568.0 * dt)
                )
        sample = max(-32767, min(32767, int(val * 18000)))
        frames.extend(struct.pack("<h", sample))

    buf = BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


_BELL_WAV_BYTES = _build_bell_wav_bytes()


def _wav_duration_seconds(wav_bytes: bytes) -> float:
    """Inspect WAV duration in seconds, returning a safe default on parse error."""
    try:
        with wave.open(BytesIO(wav_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or 22050
            return max(1.0, frames / float(rate))
    except Exception:
        return 4.0


class NotificationAudioController:
    """Plays medicine voice once (local-first with server fallback), then repeats bell chime."""

    def __init__(
        self,
        page: Any,
        audio_player: Any,
        *,
        fetch_voice_fn: Callable[..., Awaitable[tuple[bytes, int | None]]],
    ) -> None:
        self._page = page
        self._audio_player = audio_player
        self._fetch_voice_fn = fetch_voice_fn
        self._loop_task: Optional[asyncio.Task[Any]] = None
        self._active_wav_bytes: Optional[bytes] = None
        self._play_lock = asyncio.Lock()
        self._generation: int = 0
        self._reminder_id: int = 0

    async def _reset_player(self) -> None:
        try:
            self._audio_player.on_state_change = None
        except Exception:
            pass
        if getattr(self._page, "web", False) and winsound is not None and sys.platform == "win32":
            try:
                winsound.PlaySound(None, 0)
            except Exception:
                pass
            return
        try:
            await asyncio.wait_for(self._audio_player.pause(), timeout=2.0)
        except Exception:
            pass
        try:
            await asyncio.wait_for(self._audio_player.release(), timeout=2.0)
        except Exception:
            pass

    async def play_bytes(
        self,
        wav_bytes: bytes,
        *,
        wait_for_complete: bool = False,
    ) -> None:
        """Play raw WAV bytes once (via flet_audio on Android/mobile, winsound on Windows web)."""
        self._generation += 1
        my_gen = self._generation
        self._active_wav_bytes = wav_bytes

        if getattr(self._page, "web", False) and winsound is not None and sys.platform == "win32":
            try:
                winsound.PlaySound(None, 0)
                tmp_wav = Path(tempfile.gettempdir()) / "medidrishti_tts_play.wav"
                tmp_wav.write_bytes(wav_bytes)
                winsound.PlaySound(str(tmp_wav), winsound.SND_FILENAME | winsound.SND_ASYNC)
                if wait_for_complete:
                    await asyncio.sleep(min(_wav_duration_seconds(wav_bytes) + 0.4, 25.0))
            except Exception as exc:
                log_debug("AUDIO", f"winsound play error: {exc}")
            return

        done_event = asyncio.Event() if wait_for_complete else None

        def _on_state(e: Any) -> None:
            state_val = getattr(e, "state", None)
            log_debug("AUDIO", f"Audio state changed: {state_val}")
            is_done = (
                state_val == fa.AudioState.COMPLETED
                or str(state_val).lower().endswith("completed")
            )
            if is_done:
                if done_event is not None:
                    done_event.set()
                elif my_gen == self._generation:
                    async def _release_after_done() -> None:
                        if my_gen == self._generation:
                            await self._reset_player()
                    try:
                        self._page.run_task(_release_after_done)
                    except Exception:
                        pass

        async with self._play_lock:
            if my_gen != self._generation:
                return
            await self._reset_player()
            if my_gen != self._generation:
                return
            try:
                self._audio_player.on_state_change = _on_state
                self._audio_player.autoplay = False
                self._audio_player.src = wav_bytes
                self._page.update()
                await asyncio.sleep(0.15)
                if my_gen != self._generation:
                    return
                await asyncio.wait_for(self._audio_player.play(), timeout=15.0)
            except Exception as exc:
                log_debug("AUDIO", f"audio_player play error: {exc!r}")
                return

        if done_event is not None:
            max_wait = min(_wav_duration_seconds(wav_bytes) + 1.5, 30.0)
            try:
                await asyncio.wait_for(done_event.wait(), timeout=max_wait)
            except asyncio.TimeoutError:
                pass
            finally:
                if my_gen == self._generation:
                    await self._reset_player()

    async def stop(self) -> None:
        """Immediately stop any playing voice, bell chime, and background repeat loop."""
        self._generation += 1
        self._reminder_id += 1
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except (asyncio.CancelledError, Exception):
                pass
        self._loop_task = None
        self._active_wav_bytes = None
        await self._reset_player()

    async def start_reminder(
        self,
        *,
        token: str,
        phone: str,
        medicine_id: int,
        language: str,
    ) -> None:
        """Play the medicine voice once, then ring the bell repeatedly until stop() is called."""
        await self.stop()
        my_reminder_id = self._reminder_id

        async def _runner() -> None:
            lookup_key = f"med:{int(medicine_id)}:{language}"
            wav_bytes = load_local_voice_by_key(phone, lookup_key) if phone else None
            if not wav_bytes and token:
                try:
                    wav_bytes, voice_id = await self._fetch_voice_fn(
                        token,
                        medicine_id=int(medicine_id),
                        language=language,
                    )
                    if phone and wav_bytes:
                        save_local_voice(
                            phone,
                            voice_id,
                            wav_bytes,
                            lookup_key=lookup_key,
                            medicine_id=int(medicine_id),
                        )
                except Exception as exc:
                    log_debug("AUDIO", f"Fallback voice fetch failed ({lookup_key}): {exc}")

            if my_reminder_id != self._reminder_id:
                return

            if wav_bytes:
                await self.play_bytes(wav_bytes, wait_for_complete=True)

            while my_reminder_id == self._reminder_id:
                await self.play_bytes(_BELL_WAV_BYTES, wait_for_complete=False)
                await asyncio.sleep(1.5)
                if my_reminder_id != self._reminder_id:
                    return
                await self._reset_player()
                await asyncio.sleep(1.5)

        self._loop_task = asyncio.create_task(_runner())
