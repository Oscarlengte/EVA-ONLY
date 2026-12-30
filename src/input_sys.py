"""Bulletproof Windows/SDL2 input handler immune to Chinese IME (VK_PROCESSKEY) interception."""

from __future__ import annotations

import ctypes
import sys
import pygame


# USB HID scancodes (SDL2 standard, completely independent of IME or keyboard layout)
SCAN_W = 26
SCAN_A = 4
SCAN_S = 22
SCAN_D = 7
SCAN_E = 8
SCAN_F = 9
SCAN_Q = 20
SCAN_R = 21
SCAN_T = 23
SCAN_B = 5
SCAN_C = 6
SCAN_G = 10
SCAN_J = 13
SCAN_K = 14
SCAN_L = 15
SCAN_N = 17
SCAN_P = 19
SCAN_V = 25
SCAN_X = 27
SCAN_1 = 30
SCAN_2 = 31
SCAN_3 = 32
SCAN_4 = 33
SCAN_SPACE = 44
SCAN_LSHIFT = 225
SCAN_RSHIFT = 229
SCAN_UP = 82
SCAN_DOWN = 81
SCAN_LEFT = 80
SCAN_RIGHT = 79


def disable_windows_ime(hwnd: int | None = None) -> None:
    """Disable Windows IME composition on the Pygame window so WASD always registers immediately."""
    try:
        pygame.key.stop_text_input()
    except Exception:
        pass
    if sys.platform != "win32":
        return
    try:
        if hwnd is None:
            hwnd = pygame.display.get_wm_info().get("window")
        if hwnd:
            ctypes.windll.imm32.ImmAssociateContext(ctypes.c_void_p(hwnd), ctypes.c_void_p(0))
    except Exception:
        pass


class ActionInput:
    """Combines SDL scancodes, keycodes, arrow keys, and Windows GetAsyncKeyState for zero-drop controls."""

    def __init__(self) -> None:
        self.held_scans: set[int] = set()
        self.gp_actions: set[str] = set()
        self.gp_fire = False
        self.hwnd: int | None = None
        if sys.platform == "win32":
            try:
                self.hwnd = pygame.display.get_wm_info().get("window")
            except Exception:
                self.hwnd = None

    def clear(self) -> None:
        self.held_scans.clear()
        self.gp_actions.clear()
        self.gp_fire = False

    def set_gamepad_state(self, actions: set[str], fire: bool = False) -> None:
        self.gp_actions = actions
        self.gp_fire = fire

    def process_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            sc = getattr(event, "scancode", 0)
            if sc:
                self.held_scans.add(sc)
        elif event.type == pygame.KEYUP:
            sc = getattr(event, "scancode", 0)
            self.held_scans.discard(sc)
        elif event.type == pygame.WINDOWFOCUSLOST:
            self.held_scans.clear()

    def _win_vk_down(self, vk: int) -> bool:
        if sys.platform != "win32" or not self.hwnd:
            return False
        try:
            fg = ctypes.windll.user32.GetForegroundWindow()
            if fg != self.hwnd:
                return False
            return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        except Exception:
            return False

    def is_action_held(self, action: str, keys=None) -> bool:
        if action in self.gp_actions:
            return True
        if keys is None:
            keys = pygame.key.get_pressed()

        if action == "forward":
            return bool(
                keys[pygame.K_w] or keys[pygame.K_UP]
                or SCAN_W in self.held_scans or SCAN_UP in self.held_scans
                or self._win_vk_down(ord("W")) or self._win_vk_down(0x26)
            )
        if action == "backward":
            return bool(
                keys[pygame.K_s] or keys[pygame.K_DOWN]
                or SCAN_S in self.held_scans or SCAN_DOWN in self.held_scans
                or self._win_vk_down(ord("S")) or self._win_vk_down(0x28)
            )
        if action == "left":
            return bool(
                keys[pygame.K_a] or keys[pygame.K_LEFT]
                or SCAN_A in self.held_scans or SCAN_LEFT in self.held_scans
                or self._win_vk_down(ord("A")) or self._win_vk_down(0x25)
            )
        if action == "right":
            return bool(
                keys[pygame.K_d] or keys[pygame.K_RIGHT]
                or SCAN_D in self.held_scans or SCAN_RIGHT in self.held_scans
                or self._win_vk_down(ord("D")) or self._win_vk_down(0x27)
            )
        if action == "jump":
            return bool(
                keys[pygame.K_SPACE] or SCAN_SPACE in self.held_scans or self._win_vk_down(0x20)
            )
        if action == "dash":
            return bool(
                keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
                or SCAN_LSHIFT in self.held_scans or SCAN_RSHIFT in self.held_scans
                or self._win_vk_down(0x10)
            )
        if action == "at_field":
            return bool(
                keys[pygame.K_e] or SCAN_E in self.held_scans or self._win_vk_down(ord("E"))
            )
        return False
