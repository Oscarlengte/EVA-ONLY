"""Authentic Evangelion audio engine: original anime SFX clips + faithful EVA weapon acoustic design + BGM."""

from __future__ import annotations

import math
from pathlib import Path
import random
import numpy as np
import pygame

from src.config import get_app_root

SFX_DIR = get_app_root() / "assets" / "sfx"


class SoundEngine:
    """Combines authentic original EVA anime audio samples with layered EVA weapon sound design & BGM."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = False
        self.muted = False
        self.bgm_vol = 0.72
        self.sfx_vol = 0.85
        self.voice_vol = 0.90
        self.sample_rate = 44100
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self._base_volumes: dict[str, float] = {}
        self.voice_keys: set[str] = set()
        self.rifle_variants: list[pygame.mixer.Sound] = []
        self._last_play: dict[str, float] = {}
        self._active_channels: dict[str, pygame.mixer.Channel] = {}
        self._bgm_playing = False
        self.bgm_tier = ""
        self.bgm_track_name = ""
        self.bgm_track_index: dict[str, int] = {"calm": 0, "daily": 0, "alert": 0, "battle": 0, "climax": 0}
        self.custom_playlists: dict[str, list[Path]] = {"calm": [], "daily": [], "alert": [], "battle": [], "climax": []}
        self._scan_custom_music()
        if not enabled:
            return
        try:
            pygame.mixer.pre_init(self.sample_rate, -16, 2, 512)
            if not pygame.mixer.get_init():
                pygame.mixer.init(self.sample_rate, -16, 2, 512)
            pygame.mixer.set_num_channels(24)
            self.enabled = True
            self._build_procedural_weapon_and_ui_sounds()
            self._load_authentic_anime_samples()
        except Exception:
            self.enabled = False

    def _to_sound(self, mono: np.ndarray, volume: float = 0.55) -> pygame.mixer.Sound:
        clipped = np.clip(mono * volume, -1.0, 1.0)
        pcm = (clipped * 32767.0).astype(np.int16)
        stereo = np.column_stack([pcm, pcm])
        return pygame.sndarray.make_sound(stereo)

    def _add_urban_reverb(self, sig: np.ndarray, delays_ms=(38, 86, 152), gains=(0.32, 0.18, 0.09)) -> np.ndarray:
        """Add Tokyo-3 skyscraper canyon reflections for true 40-meter giant-mecha scale."""
        sr = self.sample_rate
        pad = int(sr * (max(delays_ms) / 1000.0 + 0.02))
        out = np.zeros(len(sig) + pad, dtype=np.float64)
        out[: len(sig)] += sig
        for d_ms, g in zip(delays_ms, gains):
            off = int(sr * d_ms / 1000.0)
            out[off : off + len(sig)] += sig * g
        return out

    def _load_sample(self, key: str, filename: str, volume: float = 0.65, is_voice: bool = False) -> bool:
        p = SFX_DIR / filename
        if not p.exists():
            return False
        try:
            snd = pygame.mixer.Sound(str(p))
            self._base_volumes[key] = volume
            mult = self.voice_vol if is_voice else self.sfx_vol
            snd.set_volume(volume * mult)
            self.sounds[key] = snd
            if is_voice:
                self.voice_keys.add(key)
            return True
        except Exception:
            return False

    def _load_warmed_sample(
        self,
        key: str,
        filename: str,
        volume: float = 0.45,
        max_dur: float = 1.5,
        cutoff_hz: float = 1350.0,
        fade_in: float = 0.04,
        fade_out: float = 0.18,
    ) -> bool:
        """Load an anime audio sample, trim cleanly, and FFT-soften piercing >1.5kHz screech into warm cinematic bass/mids."""
        p = SFX_DIR / filename
        if not p.exists():
            return False
        try:
            raw_snd = pygame.mixer.Sound(str(p))
            arr = pygame.sndarray.array(raw_snd).astype(np.float64) / 32768.0
            mono = arr.mean(axis=1) if arr.ndim > 1 else arr
            sr = self.sample_rate
            n_max = int(sr * max_dur)
            if len(mono) > n_max:
                mono = mono[:n_max].copy()
            n = len(mono)
            if n < 64:
                return False

            # Smooth 4th-order low-pass rolloff + gentle warm mid-bass presence shelf (removes ear-piercing screech!)
            spec = np.fft.rfft(mono)
            freqs = np.fft.rfftfreq(n, 1.0 / sr)
            lpf = 1.0 / np.sqrt(1.0 + (freqs / max(cutoff_hz, 200.0)) ** 4)
            # Gentle notch suppression around human ear maximum harshness band (2.2kHz - 5.5kHz)
            harsh_cut = 1.0 - 0.55 * np.exp(-0.5 * ((freqs - 3400.0) / 1200.0) ** 2)
            warm_boost = 1.0 + 0.30 * np.exp(-0.5 * ((freqs - 240.0) / 180.0) ** 2)
            filtered = np.fft.irfft(spec * lpf * harsh_cut * warm_boost, n=n)

            # Smooth fade-in and fade-out to eliminate pops/abrupt tails
            fi = min(int(sr * fade_in), n // 4)
            fo = min(int(sr * fade_out), n // 2)
            if fi > 1:
                filtered[:fi] *= np.linspace(0.0, 1.0, fi)
            if fo > 1:
                filtered[-fo:] *= np.linspace(1.0, 0.0, fo) ** 1.4

            peak = float(np.max(np.abs(filtered)))
            if peak > 1e-5:
                filtered = filtered / peak * 0.88
            self.sounds[key] = self._to_sound(filtered, volume=volume)
            return True
        except Exception:
            return self._load_sample(key, filename, volume=volume * 0.7)

    def _load_authentic_anime_samples(self) -> None:
        """Overlay real downloaded original Evangelion anime & studio anime SFX (de-harshed for comfortable listening)."""
        # Authentic Evangelion anime audio rips
        self._load_sample("at_block", "at_field_impact.mp3", volume=0.66)
        self._load_sample("at_deploy", "at_field_deploy.mp3", volume=0.58)
        # Warmed & trimmed Angel beam cues so charging/firing sounds deep, iconic & NEVER ear-piercing!
        self._load_warmed_sample("beam_charge", "ramiel_charge.mp3", volume=0.38, max_dur=1.45, cutoff_hz=1100.0, fade_in=0.06, fade_out=0.22)
        self._load_warmed_sample("ramiel_hum", "ramiel_clean.mp3", volume=0.40, max_dur=1.80, cutoff_hz=1300.0, fade_in=0.06, fade_out=0.24)
        self._load_warmed_sample("beam_fire", "ramiel_scream.mp3", volume=0.46, max_dur=1.55, cutoff_hz=1450.0, fade_in=0.02, fade_out=0.28)
        self._load_warmed_sample("beam_laser", "ramiel_laser.mp3", volume=0.44, max_dur=1.15, cutoff_hz=1450.0, fade_in=0.02, fade_out=0.22)
        self._load_sample("cross_explosion", "angel_cross_explosion.mp3", volume=0.72)
        self._load_sample("berserk_roar", "eva01_roar.mp3", volume=0.80)
        self._load_sample("nerv_alarm", "nerv_alarm_original.mp3", volume=0.52)
        self._load_sample("umbilical_sever", "umbilical_disconnect.mp3", volume=0.74)
        self._load_sample("congratulations", "congratulations.mp3", volume=0.72)

        # Studio anime combat foley for crisp melee, explosions, shield shatter, movement
        self._load_sample("knife_hit", "anime_melee_hit.wav", volume=0.72)
        self._load_sample("knife_whoosh", "anime_slash.wav", volume=0.62)
        self._load_sample("building_collapse", "anime_explosion.wav", volume=0.62)
        self._load_sample("at_break", "anime_shield_hit.wav", volume=0.70)
        self._load_sample("dash", "anime_dash.wav", volume=0.48)
        self._load_sample("jump", "anime_jump.wav", volume=0.44)
        self._load_sample("hit", "anime_ground_hit.wav", volume=0.66)

        # NERV Tactical Radio Battle Voice Callouts!
        for vk in (
            "vo_pattern_blue", "vo_berserk_400", "vo_the_beast", "vo_aegis_n2",
            "vo_eva08_barrage", "vo_qte_finish", "vo_wunder_fire", "vo_low_battery",
        ):
            self._load_sample(vk, f"{vk}.wav", volume=0.82, is_voice=True)

    def _build_procedural_weapon_and_ui_sounds(self) -> None:
        """Faithfully recreate Evangelion anime's iconic giant-mecha Pallet Rifle & Ultrasonic Progressive Knife."""
        sr = self.sample_rate
        rng = np.random.default_rng(1995)

        # 1. EVA-01 PALLET RIFLE (3 subtle pitch variants of 40m heavy autocannon + bolt clank + shell casing + city reverb!)
        self.rifle_variants = []
        for pitch in (0.96, 1.00, 1.05):
            dur = 0.28
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            # Massive heavy-caliber sub-bass cannon punch (95Hz -> 34Hz)
            sub_freq = (108.0 * pitch) * np.exp(-t * 22.0) + 34.0
            sub_phase = 2 * np.pi * np.cumsum(sub_freq) / sr
            cannon_body = np.tanh(np.sin(sub_phase) * 2.4) * np.exp(-t * 14.0)

            # Heavy mechanical hydraulic bolt slam & metallic breech clank
            bolt_env = np.exp(-t * 48.0)
            bolt = (
                np.sin(2 * np.pi * 680.0 * pitch * t) * 0.45
                + np.sin(2 * np.pi * 1340.0 * pitch * t) * 0.35
                + np.sin(2 * np.pi * 2420.0 * pitch * t) * 0.22
            ) * bolt_env

            # High-pressure supersonic gunshot blast noise (band-shaped)
            white = rng.uniform(-1.0, 1.0, len(t))
            blast = np.convolve(white, np.ones(4) / 4.0, mode="same") * np.exp(-t * 24.0) * 1.15

            # Giant ejected brass shell casing metallic clink (delayed ~70ms)
            t_shell = np.maximum(0.0, t - 0.068)
            shell_mask = (t >= 0.068).astype(np.float64)
            shell = (
                (np.sin(2 * np.pi * 3180.0 * pitch * t_shell) + 0.6 * np.sin(2 * np.pi * 4720.0 * pitch * t_shell))
                * np.exp(-t_shell * 36.0)
                * shell_mask
                * 0.16
            )

            dry = np.tanh((cannon_body * 1.15 + blast * 0.85 + bolt * 0.65) * 1.35) + shell
            wet = self._add_urban_reverb(dry, delays_ms=(46, 105), gains=(0.28, 0.13))
            self.rifle_variants.append(self._to_sound(wet, volume=0.58))
        self.sounds["rifle"] = self.rifle_variants[0]

        # 2. PROGRESSIVE KNIFE (高振动粒子刀 — iconic EVA high-frequency ultrasonic piezoelectric vibration + plasma tear!)
        dur = 0.36
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        # Mechanical shoulder-pylon latch snap at t=0
        latch = rng.uniform(-1.0, 1.0, len(t)) * np.exp(-t * 140.0) * 0.9
        # Iconic EVA ultrasonic vibro-blade oscillating shimmer (3600-5200Hz FM buzz)
        vib_mod = 420.0 * np.sin(2 * np.pi * 62.0 * t)
        vib_freq = 4100.0 - 950.0 * (t / dur) + vib_mod
        vib_phase = 2 * np.pi * np.cumsum(vib_freq) / sr
        ultrasonic = (
            np.sin(vib_phase) * 0.45
            + np.sin(vib_phase * 0.502) * 0.35
            + np.sin(2 * np.pi * (1650.0 - 1100.0 * (t / dur)) * t) * 0.40
        ) * (np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.55) * np.exp(-t * 3.8)
        # Air tear sweep
        tear = np.convolve(rng.uniform(-1.0, 1.0, len(t)), np.ones(6) / 6.0, mode="same") * np.exp(-t * 11.0) * 0.75
        knife_sig = self._add_urban_reverb(np.tanh((latch + ultrasonic * 1.1 + tear) * 1.25), delays_ms=(32,), gains=(0.22,))
        self.sounds["knife"] = self._to_sound(knife_sig, volume=0.62)

        # 3. Pallet Rifle Heavy Magazine Reload Clack-Clank
        dur = 0.42
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        c1 = np.exp(-np.abs(t - 0.04) * 110.0) * (np.sin(2 * np.pi * 420.0 * t) + rng.uniform(-0.4, 0.4, len(t)))
        c2 = np.exp(-np.abs(t - 0.24) * 90.0) * (np.sin(2 * np.pi * 760.0 * t) + 0.5 * np.sin(2 * np.pi * 1520.0 * t))
        c3 = np.exp(-np.abs(t - 0.34) * 100.0) * (np.sin(2 * np.pi * 540.0 * t) + rng.uniform(-0.3, 0.3, len(t)))
        self.sounds["reload"] = self._to_sound(np.tanh((c1 + c2 + c3) * 1.4), volume=0.48)

        # 4. Authentic EVA Digital Internal Battery Countdown Beep (crisp 2040Hz surgical pulse)
        t = np.linspace(0, 0.11, int(sr * 0.11), endpoint=False)
        env = np.minimum(t / 0.005, 1.0) * np.minimum((0.11 - t) / 0.015, 1.0)
        beep = (np.sin(2 * np.pi * 2040.0 * t) * 0.7 + np.sin(2 * np.pi * 4080.0 * t) * 0.2) * env
        self.sounds["battery_beep"] = self._to_sound(beep, volume=0.34)

        # 5. Operation Yashima Positron Cannon & Spear of Longinus & Unit Switch SFX
        # Positron Superconducting Cannon Blast (180,000,000 kW plasma discharge!)
        dur = 1.10
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.exp(-t * 2.6) * (1.0 - np.exp(-t * 140.0))
        p_sub = np.sin(2 * np.pi * (145.0 * np.exp(-t * 2.4) + 32.0) * t) * 1.15
        p_hi = np.sin(2 * np.pi * (2800.0 * np.exp(-t * 5.2) + 420.0) * t) * 0.55 * np.exp(-t * 4.0)
        p_crackle = np.convolve(rng.uniform(-1.0, 1.0, len(t)), np.ones(5) / 5.0, mode="same") * 0.95
        p_sig = self._add_urban_reverb(np.tanh((p_sub + p_hi + p_crackle) * 1.45) * env, delays_ms=(62, 140), gains=(0.35, 0.18))
        self.sounds["positron_fire"] = self._to_sound(p_sig, volume=0.72)

        # Spear of Longinus helical sacred resonance throw
        dur = 0.85
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.55 * np.exp(-t * 1.8)
        f_sw = 920.0 * np.exp(-t * 1.8) + 210.0 + 75.0 * np.sin(2 * np.pi * 22.0 * t)
        ph = 2 * np.pi * np.cumsum(f_sw) / sr
        sp_sig = (np.sin(ph) * 0.55 + np.sin(ph * 1.5) * 0.35 + np.sin(ph * 2.01) * 0.25 + rng.uniform(-0.35, 0.35, len(t)) * np.exp(-t * 6.0)) * env
        self.sounds["longinus_throw"] = self._to_sound(self._add_urban_reverb(np.tanh(sp_sig * 1.35)), volume=0.68)

        # NERV Unit Switch Relay Chime + Hydraulic Lock
        t = np.linspace(0, 0.32, int(sr * 0.32), endpoint=False)
        u_sig = (
            np.sin(2 * np.pi * 580.0 * t) * np.exp(-t * 16.0) * 0.5
            + np.sin(2 * np.pi * 1160.0 * np.maximum(t - 0.07, 0.0)) * (t >= 0.07) * np.exp(-np.maximum(t - 0.07, 0.0) * 14.0) * 0.55
            + rng.uniform(-0.35, 0.35, len(t)) * np.exp(-t * 65.0)
        )
        self.sounds["unit_switch"] = self._to_sound(u_sig, volume=0.52)

        # 6. Fallbacks for other cues if any mp3 missing
        t = np.linspace(0, 0.032, int(sr * 0.032), endpoint=False)
        self.sounds["vn_blip"] = self._to_sound(np.sin(2 * np.pi * 920.0 * t) * np.exp(-t * 95.0), 0.16)

        t = np.linspace(0, 0.26, int(sr * 0.26), endpoint=False)
        chime = (
            np.sin(2 * np.pi * 660.0 * t) * np.exp(-t * 12.0) * 0.55
            + np.sin(2 * np.pi * 990.0 * np.maximum(t - 0.06, 0.0)) * (t >= 0.06) * np.exp(-np.maximum(t - 0.06, 0.0) * 10.0) * 0.55
        )
        self.sounds["vn_choice"] = self._to_sound(chime, 0.34)

        # Classic EVA Episode Title Card timpani impact
        t = np.linspace(0, 0.95, int(sr * 0.95), endpoint=False)
        drum = np.sin(2 * np.pi * (120.0 * np.exp(-t * 3.5) + 52.0) * t) * np.exp(-t * 3.6)
        self.sounds["title_impact"] = self._to_sound(np.tanh(drum * 1.4), 0.60)

        # Warm low-end Angel lunge windup (deep ominous bass swell — zero shrill frequencies!)
        dur = 0.56
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.85
        f_lunge = 72.0 + 165.0 * (t / dur) ** 1.6
        ph_l = 2 * np.pi * np.cumsum(f_lunge) / sr
        lunge_sig = (np.sin(ph_l) * 0.72 + np.sin(ph_l * 2.0) * 0.25 + np.convolve(rng.uniform(-0.35, 0.35, len(t)), np.ones(18) / 18.0, mode="same")) * env
        self.sounds["lunge_charge"] = self._to_sound(np.tanh(lunge_sig * 1.25), volume=0.46)

        # Punchy warm mid-bass Angel plasma barrage volley pulse (replaces repetitive 5s scream on barrages!)
        dur = 0.36
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.exp(-t * 7.5) * (1.0 - np.exp(-t * 110.0))
        f_bar = 340.0 * np.exp(-t * 6.5) + 88.0
        ph_b = 2 * np.pi * np.cumsum(f_bar) / sr
        bar_sig = (np.sin(ph_b) * 0.75 + np.sin(ph_b * 1.5) * 0.28 + np.convolve(rng.uniform(-0.4, 0.4, len(t)), np.ones(10) / 10.0, mode="same") * 0.55) * env
        self.sounds["barrage_fire"] = self._to_sound(self._add_urban_reverb(np.tanh(bar_sig * 1.3), delays_ms=(45,), gains=(0.24,)), volume=0.46)

        # 7. Crisp Anime Attack-Flash Telegraph Glint ("SHING!!" warning chime before enemy strikes!)
        dur = 0.24
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.exp(-t * 13.0) * (1.0 - np.exp(-t * 220.0))
        cue_sig = (np.sin(2 * np.pi * 2480.0 * t) * 0.55 + np.sin(2 * np.pi * 3720.0 * t) * 0.38 + np.sin(2 * np.pi * 4960.0 * t) * 0.22) * env
        self.sounds["parry_cue"] = self._to_sound(cue_sig, volume=0.44)
        self._base_volumes["parry_cue"] = 0.44

        # 8. Supercharged Perfect A.T. Deflect Boom (Sekiro-style golden resonant metallic ring + sub-bass!)
        dur = 0.52
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        sub_p = np.sin(2 * np.pi * (128.0 * np.exp(-t * 7.5) + 46.0) * t) * np.exp(-t * 5.2) * 1.15
        bell = (np.sin(2 * np.pi * 1580.0 * t) * 0.55 + np.sin(2 * np.pi * 2370.0 * t) * 0.38 + np.sin(2 * np.pi * 3160.0 * t) * 0.24) * np.exp(-t * 7.8)
        self.sounds["parry_boom"] = self._to_sound(self._add_urban_reverb(np.tanh((sub_p + bell) * 1.35), delays_ms=(42, 95), gains=(0.30, 0.14)), volume=0.68)
        self._base_volumes["parry_boom"] = 0.68

        # 9. Perfect Dodge / Witch-Time Bullet-Time Bass Drop Whoosh!
        dur = 0.46
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.65
        f_sl = 320.0 * np.exp(-t * 6.2) + 44.0
        ph_sl = 2 * np.pi * np.cumsum(f_sl) / sr
        sl_sig = (np.sin(ph_sl) * 0.85 + np.sin(ph_sl * 2.02) * 0.30 + np.sin(2 * np.pi * (920.0 * np.exp(-t * 4.5) + 220.0) * t) * 0.25) * env
        self.sounds["slowmo_in"] = self._to_sound(np.tanh(sl_sig * 1.3), volume=0.62)
        self._base_volumes["slowmo_in"] = 0.62

        # 10. Playful Pen Pen Squawk ("KWAAK!") & Comic Anime Catch Discovery Sting ("DING-DUN!")
        dur = 0.26
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        f_sq = 640.0 + 380.0 * np.sin(np.pi * t / dur) + 60.0 * np.sin(2 * np.pi * 28.0 * t)
        ph_sq = 2 * np.pi * np.cumsum(f_sq) / sr
        sq_env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.6
        sq_sig = (np.sin(ph_sq) * 0.62 + np.sin(ph_sq * 2.0) * 0.32 + np.sin(ph_sq * 3.0) * 0.16) * sq_env
        self.sounds["penpen_squawk"] = self._to_sound(np.tanh(sq_sig * 1.3), volume=0.58)
        self._base_volumes["penpen_squawk"] = 0.58

        # 11. Atmospheric Low-Frequency NERV Elevator Cabin Hum (TV Ep.22 tense silence)
        dur = 1.65
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.5
        hum = (np.sin(2 * np.pi * 58.0 * t) * 0.58 + np.sin(2 * np.pi * 116.0 * t) * 0.24 + np.sin(2 * np.pi * 174.0 * t) * 0.09) * env
        self.sounds["elevator_hum"] = self._to_sound(hum, volume=0.22)
        self._base_volumes["elevator_hum"] = 0.22

        # 12. Crisp Snappy Rhythm Live Drum / Rim-Click Hit
        dur = 0.095
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        snare_body = np.sin(2 * np.pi * (210.0 * np.exp(-t * 28.0) + 112.0) * t) * np.exp(-t * 40.0)
        snare_snap = rng.uniform(-0.8, 0.8, len(t)) * np.exp(-t * 68.0)
        self.sounds["live_drum"] = self._to_sound(np.tanh((snare_body * 0.72 + snare_snap * 0.52) * 1.3), volume=0.46)
        self._base_volumes["live_drum"] = 0.46

        dur = 0.34
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        c_hi = np.sin(2 * np.pi * 1175.0 * t) * np.exp(-t * 14.0) * 0.65
        c_hi2 = np.sin(2 * np.pi * 1760.0 * np.maximum(t - 0.055, 0.0)) * (t >= 0.055) * np.exp(-np.maximum(t - 0.055, 0.0) * 9.5) * 0.65
        c_pop = np.sin(2 * np.pi * (420.0 * np.exp(-t * 16.0) + 120.0) * t) * np.exp(-t * 22.0) * 0.55
        self.sounds["catch_alert"] = self._to_sound(np.tanh((c_hi + c_hi2 + c_pop) * 1.25), volume=0.62)
        self._base_volumes["catch_alert"] = 0.62

        # 11. Kitchen Microwave "DING!" & 1995 CRT TV Channel Click
        dur = 0.55
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        bell_m = (np.sin(2 * np.pi * 2120.0 * t) * 0.65 + np.sin(2 * np.pi * 4240.0 * t) * 0.25) * np.exp(-t * 5.8)
        self.sounds["microwave_ding"] = self._to_sound(bell_m, volume=0.52)
        self._base_volumes["microwave_ding"] = 0.52

        dur = 0.08
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        clk = (rng.uniform(-0.8, 0.8, len(t)) * np.exp(-t * 95.0) + np.sin(2 * np.pi * 1240.0 * t) * np.exp(-t * 60.0) * 0.5)
        self.sounds["tv_click"] = self._to_sound(np.tanh(clk * 1.3), volume=0.44)
        self._base_volumes["tv_click"] = 0.44

        # Safe fallback aliases
        for fallback_key in ("at_block", "at_deploy", "at_break", "beam_charge", "beam_fire", "cross_explosion", "berserk_roar", "nerv_alarm", "umbilical_sever", "dash", "jump", "hit", "knife_hit"):
            self.sounds.setdefault(fallback_key, self.sounds["title_impact"])

    def _scan_custom_music(self) -> None:
        """Create and scan user-customizable `music_custom/` folder for .mp3 / .ogg / .wav playlists!"""
        root = get_app_root() / "music_custom"
        exts = {".mp3", ".ogg", ".wav", ".flac"}
        try:
            root.mkdir(parents=True, exist_ok=True)
            for tier in ("calm", "alert", "battle", "climax"):
                (root / tier).mkdir(exist_ok=True)
            readme = root / "カスタムBGM説明.txt"
            if not readme.exists():
                readme.write_text(
                    "お好みの .mp3 / .ogg / .wav 音源を各サブフォルダに入れると、原作サントラに加えて再生リストへ自動追加されます（ゲーム中 [N] で曲送り）：\n"
                    "- calm/   ：タイトル画面・第3村・日常・アーカイブ用BGM\n"
                    "- alert/  ：NERV警報・格納庫・戦術指令・演習準備用BGM\n"
                    "- battle/ ：使徒迎撃戦・ヤシマ作戦・ヴンダー甲板戦用BGM\n"
                    "- climax/ ：400%覚醒・獣化・EoE量産機戦・フォースインパクト用BGM\n"
                    "このフォルダ直下に置いた楽曲は全戦闘リストに追加されます。\n",
                    encoding="utf-8",
                )
            root_tracks = sorted([p for p in root.iterdir() if p.is_file() and p.suffix.lower() in exts])
            for tier in ("calm", "alert", "battle", "climax"):
                sub = sorted([p for p in (root / tier).iterdir() if p.is_file() and p.suffix.lower() in exts])
                if tier in ("battle", "climax"):
                    self.custom_playlists[tier] = sub + root_tracks
                else:
                    self.custom_playlists[tier] = sub
        except Exception:
            pass

    OST_DISPLAY_NAMES = {
        "bgm_ost_misato": "MISATO (鷺巣詩郎)",
        "bgm_ost_asuka": "ASUKA STRIKES! (鷺巣詩郎)",
        "bgm_ost_barefoot": "BAREFOOT IN THE PARK (鷺巣詩郎)",
        "bgm_ost_rei1": "Rei I (鷺巣詩郎)",
        "bgm_ost_tokyo3": "TOKYO-3 (鷺巣詩郎)",
        "bgm_ost_fly_me": "FLY ME TO THE MOON",
        "bgm_ost_nerv": "NERV (鷺巣詩郎)",
        "bgm_ost_angel_attack": "ANGEL ATTACK",
        "bgm_ost_eva01": "EVA-01 (鷺巣詩郎)",
        "bgm_ost_decisive_battle": "DECISIVE BATTLE",
        "bgm_ost_dance": "Dance Like You Want to Win!",
        "bgm_eva_battle": "残酷な天使のテーゼ",
        "bgm_ost_the_beast2": "THE BEAST II",
        "bgm_ost_thanatos": "THANATOS",
        "bgm_ost_the_beast": "THE BEAST",
        "bgm_tomori_dance": "我知道你们想听什么 (高松灯企鹅)",
    }

    def _get_tier_tracks(self, tier: str) -> list[Path]:
        defaults = {
            "daily": [
                SFX_DIR / "bgm_ost_misato.mp3",
                SFX_DIR / "bgm_ost_asuka.mp3",
                SFX_DIR / "bgm_ost_barefoot.mp3",
                SFX_DIR / "bgm_ost_tokyo3.mp3",
            ],
            "calm": [
                SFX_DIR / "bgm_ost_rei1.mp3",
                SFX_DIR / "bgm_ost_barefoot.mp3",
                SFX_DIR / "bgm_ost_misato.mp3",
                SFX_DIR / "bgm_ost_tokyo3.mp3",
                SFX_DIR / "bgm_ost_fly_me.mp3",
                SFX_DIR / "bgm_calm.wav",
            ],
            "alert": [
                SFX_DIR / "bgm_ost_nerv.mp3",
                SFX_DIR / "bgm_ost_angel_attack.mp3",
                SFX_DIR / "bgm_ost_eva01.mp3",
                SFX_DIR / "bgm_alert.wav",
            ],
            "battle": [
                SFX_DIR / "bgm_ost_decisive_battle.mp3",
                SFX_DIR / "bgm_eva_battle.mp3",
                SFX_DIR / "bgm_ost_dance.mp3",
            ],
            "climax": [
                SFX_DIR / "bgm_ost_the_beast2.mp3",
                SFX_DIR / "bgm_ost_thanatos.mp3",
                SFX_DIR / "bgm_ost_the_beast.mp3",
                SFX_DIR / "bgm_eva_battle.mp3",
            ],
        }
        custom = self.custom_playlists.get(tier, [])
        built = [p for p in defaults.get(tier, [SFX_DIR / "bgm_ost_decisive_battle.mp3"]) if p.exists()]
        return custom + built

    def switch_bgm(self, tier: str = "battle", force: bool = False) -> str:
        """Smoothly crossfade between 4 dynamic original Shiro Sagisu Evangelion OST tiers: calm / alert / battle / climax."""
        if not self.enabled:
            return ""
        if tier == self.bgm_tier and self._bgm_playing and not force:
            return self.bgm_track_name
        tracks = self._get_tier_tracks(tier)
        if not tracks:
            return ""
        idx = self.bgm_track_index.get(tier, 0) % len(tracks)
        chosen = tracks[idx]
        vol_map = {"calm": 0.42, "daily": 0.42, "alert": 0.40, "battle": 0.40, "climax": 0.46}
        try:
            if self._bgm_playing:
                pygame.mixer.music.fadeout(320)
            pygame.mixer.music.load(str(chosen))
            pygame.mixer.music.set_volume(0.0 if self.muted else vol_map.get(tier, 0.40) * self.bgm_vol)
            pygame.mixer.music.play(-1, fade_ms=420)
            self._bgm_playing = True
            self.bgm_tier = tier
            self.bgm_track_name = self.OST_DISPLAY_NAMES.get(chosen.stem, chosen.stem)
            return self.bgm_track_name
        except Exception:
            return ""

    def apply_volumes(self, bgm_vol: float, sfx_vol: float, voice_vol: float) -> None:
        """Apply independent BGM / SFX / Voice sliders live from SettingsUI."""
        self.bgm_vol = max(0.0, min(1.0, float(bgm_vol)))
        self.sfx_vol = max(0.0, min(1.0, float(sfx_vol)))
        self.voice_vol = max(0.0, min(1.0, float(voice_vol)))
        if not self.enabled:
            return
        vol_map = {"calm": 0.34, "daily": 0.36, "alert": 0.32, "battle": 0.32, "climax": 0.38}
        try:
            if self._bgm_playing:
                pygame.mixer.music.set_volume(0.0 if self.muted else vol_map.get(self.bgm_tier, 0.32) * self.bgm_vol)
        except Exception:
            pass
        for k, snd in self.sounds.items():
            base = self._base_volumes.get(k, 0.55)
            mult = self.voice_vol if k in self.voice_keys else self.sfx_vol
            try:
                snd.set_volume(base * mult)
            except Exception:
                pass
        for rs in self.rifle_variants:
            try:
                rs.set_volume(0.58 * self.sfx_vol)
            except Exception:
                pass

    def play_voice(self, key: str, min_interval: float = 1.2) -> None:
        """Play one NERV tactical battle voice callout cleanly without overlapping previous voices."""
        if not self.enabled or self.muted or self.voice_vol <= 0.01 or key not in self.sounds:
            return
        now = pygame.time.get_ticks() * 0.001
        if now - self._last_play.get(key, -10.0) < min_interval:
            return
        self._last_play[key] = now
        prev = self._active_channels.get("__voice__")
        if prev is not None and prev.get_busy():
            prev.fadeout(90)
        try:
            ch = self.sounds[key].play()
            if ch is not None:
                self._active_channels["__voice__"] = ch
        except Exception:
            pass

    def next_bgm_track(self) -> str:
        """Skip to next song in current BGM tier (hotkey [N])."""
        tier = self.bgm_tier or "calm"
        self._scan_custom_music()
        tracks = self._get_tier_tracks(tier)
        if not tracks:
            return ""
        self.bgm_track_index[tier] = (self.bgm_track_index.get(tier, 0) + 1) % len(tracks)
        return self.switch_bgm(tier, force=True)

    def start_battle_bgm(self) -> None:
        self.switch_bgm("battle")

    def play_rhythm_track(self, filename: str = "bgm_ost_dance.mp3") -> bool:
        """Start exact-sync original OST track from t=0.0 for the 62s Episode 09 Rhythm Sync Battle!"""
        if not self.enabled:
            return False
        p = SFX_DIR / filename
        if not p.exists():
            p = SFX_DIR / "bgm_eva_battle.mp3"
        if not p.exists():
            return False
        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.load(str(p))
            pygame.mixer.music.set_volume(0.0 if self.muted else 0.48 * self.bgm_vol)
            pygame.mixer.music.play(0, start=0.0)
            self._bgm_playing = True
            self.bgm_tier = "rhythm"
            self.bgm_track_name = self.OST_DISPLAY_NAMES.get(p.stem, p.stem)
            return True
        except Exception:
            return False

    def stop_bgm(self) -> None:
        if not self.enabled:
            return
        try:
            pygame.mixer.music.fadeout(450)
            self._bgm_playing = False
            self.bgm_tier = ""
        except Exception:
            pass

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.muted:
            try:
                pygame.mixer.music.set_volume(0.0)
            except Exception:
                pass
        elif self._bgm_playing:
            try:
                vol_map = {"calm": 0.34, "daily": 0.36, "alert": 0.32, "battle": 0.32, "climax": 0.38}
                pygame.mixer.music.set_volume(vol_map.get(self.bgm_tier, 0.32) * self.bgm_vol)
            except Exception:
                pass
        return self.muted

    def stop(self, name: str, fade_ms: int = 120) -> None:
        ch = self._active_channels.get(name)
        if ch is not None:
            try:
                if fade_ms > 0:
                    ch.fadeout(fade_ms)
                else:
                    ch.stop()
            except Exception:
                pass

    def play(self, name: str, min_interval: float = 0.04) -> None:
        if not self.enabled or self.muted:
            return
        now = pygame.time.get_ticks() * 0.001
        if now - self._last_play.get(name, -10.0) < min_interval:
            return
        self._last_play[name] = now
        try:
            if name == "rifle" and self.rifle_variants:
                random.choice(self.rifle_variants).play()
                return
            if name == "knife":
                # Layer authentic ultrasonic Progressive Knife buzz WITH studio anime slash whoosh!
                self.sounds["knife"].play()
                if "knife_whoosh" in self.sounds:
                    self.sounds["knife_whoosh"].play()
                return
            if name in self.sounds:
                # Prevent Angel charging cues from overlapping/stacking harshly!
                if name in ("beam_charge", "lunge_charge", "beam_fire"):
                    prev = self._active_channels.get(name)
                    if prev is not None and prev.get_busy():
                        prev.fadeout(80)
                    ch = self.sounds[name].play()
                    if ch is not None:
                        self._active_channels[name] = ch
                else:
                    self.sounds[name].play()
        except Exception:
            pass
