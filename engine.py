# roblox_manager/engine.py
"""Asynchronous Roblox client monitor, Auto RAM Saver, ROBlOX_singletonEvent
multi-instance engine, and single-screen window manager."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from .storage import AppSettings, SettingsStore
from .win32_utils import (
    ProcessInfo,
    TrimResult,
    arrange_roblox_windows,
    close_client_process,
    disable_roblox_singleton_events,
    focus_window,
    get_roblox_clients,
    list_processes_by_name,
    send_escape_pulse,
    set_windows_state,
    trim_process_memory,
)


@dataclass
class ManagedClient:
    pid: int
    hwnd: Optional[int] = None
    window_title: str = ""
    window_state: str = "Background"
    working_set_mb: float = 0.0
    private_mb: float = 0.0
    created_ts: float = 0.0
    selected: bool = True
    last_trim_text: str = "--"
    last_saved_mb: float = 0.0
    singleton_cleared: bool = False


class MultiClientEngine:
    """Tracks all running Roblox clients, trims RAM automatically, and arranges windows."""

    def __init__(
        self,
        store: SettingsStore,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.store = store
        self._on_log = on_log
        self._lock = threading.RLock()

        self.clients: Dict[int, ManagedClient] = {}
        self.total_ws_mb: float = 0.0
        self.total_priv_mb: float = 0.0
        self.cumulative_saved_mb: float = 0.0
        self.last_trim_saved_mb: float = 0.0
        self.singleton_closed_total: int = 0

        self._last_trim_map: Dict[int, float] = {}
        self._singleton_attempts: Dict[int, int] = {}
        self._known_window_pids: set[int] = set()

        self._last_auto_trim_ts: float = time.time()
        self._last_auto_maint_ts: float = time.time()
        self._stop_event = threading.Event()

        self._poll_once()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    @property
    def settings(self) -> AppSettings:
        return self.store.settings

    def log(self, message: str) -> None:
        if self._on_log:
            self._on_log(message)

    def shutdown(self) -> None:
        self._stop_event.set()

    def next_trim_in_sec(self) -> int:
        if not self.settings.ram_auto_trim:
            return -1
        rem = self.settings.ram_trim_interval_sec - (time.time() - self._last_auto_trim_ts)
        return max(0, int(rem))

    def next_maintenance_in_sec(self) -> int:
        if not self.settings.auto_maintenance:
            return -1
        rem = (self.settings.maintenance_interval_min * 60) - (
            time.time() - self._last_auto_maint_ts
        )
        return max(0, int(rem))

    # ------------------------------------------------------------------
    # Background Polling, Auto-Singleton, Auto-Arrange, & Auto RAM Saver
    # ------------------------------------------------------------------

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                new_window_appeared = self._poll_once()
                self._check_singleton()
                if new_window_appeared and self.settings.auto_arrange_new_clients:
                    self.arrange_windows(selected_only=False)
                self._check_timers()
            except Exception as exc:
                self.log(f"Monitor error: {exc}")
            self._stop_event.wait(1.0)

    def _poll_once(self) -> bool:
        procs = get_roblox_clients()
        by_pid: Dict[int, ProcessInfo] = {p.pid: p for p in procs}
        new_window_appeared = False

        with self._lock:
            # Remove exited clients
            for dead in [pid for pid in self.clients if pid not in by_pid]:
                del self.clients[dead]
                self._last_trim_map.pop(dead, None)
                self._singleton_attempts.pop(dead, None)
                self._known_window_pids.discard(dead)

            # Add or update active clients
            for pid, info in by_pid.items():
                if pid not in self.clients:
                    self.clients[pid] = ManagedClient(
                        pid=pid,
                        hwnd=info.hwnd,
                        window_title=info.window_title,
                        window_state=info.window_state,
                        working_set_mb=info.working_set_mb,
                        private_mb=info.private_mb,
                        created_ts=info.created_ts,
                        selected=self.settings.auto_select_new,
                    )
                else:
                    c = self.clients[pid]
                    c.hwnd = info.hwnd
                    c.window_title = info.window_title
                    c.window_state = info.window_state
                    c.working_set_mb = info.working_set_mb
                    c.private_mb = info.private_mb
                    if not c.created_ts:
                        c.created_ts = info.created_ts

                if info.hwnd and pid not in self._known_window_pids:
                    self._known_window_pids.add(pid)
                    new_window_appeared = True

            self.total_ws_mb = sum(c.working_set_mb for c in self.clients.values())
            self.total_priv_mb = sum(c.private_mb for c in self.clients.values())

        return new_window_appeared

    def _check_singleton(self) -> None:
        if not self.settings.auto_disable_singleton:
            return
        with self._lock:
            to_scan = [
                pid
                for pid, c in self.clients.items()
                if not c.singleton_cleared and self._singleton_attempts.get(pid, 0) < 6
            ]
        if not to_scan:
            return

        closed, logs = disable_roblox_singleton_events(to_scan)
        with self._lock:
            for pid in to_scan:
                self._singleton_attempts[pid] = self._singleton_attempts.get(pid, 0) + 1
            if closed > 0:
                self.singleton_closed_total += closed
                for pid in to_scan:
                    if pid in self.clients:
                        self.clients[pid].singleton_cleared = True
        for entry in logs:
            self.log(entry)

    def _check_timers(self) -> None:
        now = time.time()
        if self.settings.ram_auto_trim and (now - self._last_auto_trim_ts) >= max(
            10, self.settings.ram_trim_interval_sec
        ):
            self._last_auto_trim_ts = now
            if self.clients:
                self.trim_clients(selected_only=False, force=False)

        if self.settings.auto_maintenance and (now - self._last_auto_maint_ts) >= (
            max(1, self.settings.maintenance_interval_min) * 60
        ):
            self._last_auto_maint_ts = now
            if self.clients:
                self.run_maintenance_cycle(selected_only=False)

    # ------------------------------------------------------------------
    # Selection helpers
    # ------------------------------------------------------------------

    def get_ordered_clients(self) -> List[ManagedClient]:
        with self._lock:
            return [self.clients[pid] for pid in sorted(self.clients.keys())]

    def get_selected_pids(self) -> List[int]:
        with self._lock:
            return [pid for pid, c in self.clients.items() if c.selected]

    def set_all_selected(self, value: bool) -> None:
        with self._lock:
            for c in self.clients.values():
                c.selected = value

    def toggle_selected(self, pid: int) -> None:
        with self._lock:
            if pid in self.clients:
                self.clients[pid].selected = not self.clients[pid].selected

    # ------------------------------------------------------------------
    # RAM Optimization
    # ------------------------------------------------------------------

    def trim_clients(self, *, selected_only: bool = False, force: bool = True) -> List[TrimResult]:
        with self._lock:
            pids = [
                pid
                for pid, c in sorted(self.clients.items())
                if (not selected_only or c.selected)
            ]
        if not pids:
            if force:
                self.log("No matching Roblox clients to trim.")
            return []

        s = self.settings
        results: List[TrimResult] = []
        for pid in pids:
            res = trim_process_memory(
                pid,
                min_mb=s.ram_min_mb,
                spawn_grace_sec=s.ram_spawn_grace_sec,
                cooldown_sec=s.ram_cooldown_sec,
                last_trim_map=self._last_trim_map,
                skip_foreground=s.ram_skip_foreground,
                force=force,
            )
            results.append(res)

        trimmed_cnt = 0
        before_sum = 0.0
        after_sum = 0.0
        saved_sum = 0.0
        with self._lock:
            for res in results:
                c = self.clients.get(res.pid)
                if res.trimmed:
                    trimmed_cnt += 1
                    before_sum += res.before_mb
                    after_sum += res.after_mb
                    saved_sum += res.saved_mb
                    if c:
                        c.working_set_mb = res.after_mb
                        c.last_saved_mb = res.saved_mb
                        c.last_trim_text = (
                            f"{res.before_mb:,.0f} -> {res.after_mb:,.0f} MB (-{res.saved_mb:,.0f})"
                        )
                elif c and res.skipped_reason:
                    c.last_trim_text = f"Skipped: {res.skipped_reason}"

            if trimmed_cnt > 0:
                self.last_trim_saved_mb = saved_sum
                self.cumulative_saved_mb += saved_sum
                self.total_ws_mb = sum(cl.working_set_mb for cl in self.clients.values())

        if trimmed_cnt > 0:
            pct = (saved_sum / before_sum * 100.0) if before_sum > 0 else 0.0
            self.log(
                f"Trimmed {trimmed_cnt} client(s): {before_sum:,.0f} -> {after_sum:,.0f} MB "
                f"(saved {saved_sum:,.0f} MB, -{pct:.0f}%)."
            )
        elif force:
            reasons = [r.skipped_reason for r in results if r.skipped_reason]
            if reasons:
                self.log(f"RAM trim skipped: {reasons[0]}")

        self._last_auto_trim_ts = time.time()
        return results

    def clear_singleton_now(self) -> int:
        pids = list_processes_by_name("RobloxPlayerBeta.exe")
        if not pids:
            self.log("No running Roblox processes found.")
            return 0
        closed, logs = disable_roblox_singleton_events(pids)
        with self._lock:
            self.singleton_closed_total += closed
            if closed > 0:
                for p in pids:
                    if p in self.clients:
                        self.clients[p].singleton_cleared = True
        for entry in logs:
            self.log(entry)
        if closed == 0 and not logs:
            self.log("No active ROBLOX_singletonEvent handles found.")
        return closed

    # ------------------------------------------------------------------
    # Window Management & One-Screen Tiling
    # ------------------------------------------------------------------

    def _to_process_infos(self, selected_only: bool) -> List[ProcessInfo]:
        with self._lock:
            items = [
                c
                for _, c in sorted(self.clients.items())
                if (not selected_only or c.selected)
            ]
        return [
            ProcessInfo(
                pid=c.pid,
                exe_name="RobloxPlayerBeta.exe",
                hwnd=c.hwnd,
                window_title=c.window_title,
                window_state=c.window_state,
                working_set_mb=c.working_set_mb,
                private_mb=c.private_mb,
                created_ts=c.created_ts,
            )
            for c in items
        ]

    def arrange_windows(self, *, selected_only: bool = False) -> int:
        s = self.settings
        clients = self._to_process_infos(selected_only)
        count = arrange_roblox_windows(
            clients,
            layout_mode=s.layout_mode,
            monitor_mode=s.monitor_mode,
            win_w=s.window_width,
            win_h=s.window_height,
            scale_to_fit=s.scale_to_fit,
            restore_minimized=s.restore_minimized_on_arrange,
            cascade_step=s.cascade_step,
            offset_left=s.offset_left,
            offset_right=s.offset_right,
            offset_top=s.offset_top,
            offset_bottom=s.offset_bottom,
        )
        self._poll_once()
        self.log(
            f"Arranged {count} client(s) onto {s.monitor_mode} ({s.layout_mode})."
        )
        return count

    def minimize_clients(self, *, selected_only: bool = False) -> int:
        clients = self._to_process_infos(selected_only)
        hwnds = [c.hwnd for c in clients if c.hwnd]
        count = set_windows_state(hwnds, minimize=True)
        self._poll_once()
        self.log(f"Minimized {count} client(s).")
        return count

    def restore_clients(self, *, selected_only: bool = False) -> int:
        clients = self._to_process_infos(selected_only)
        hwnds = [c.hwnd for c in clients if c.hwnd]
        count = set_windows_state(hwnds, minimize=False)
        self._poll_once()
        self.log(f"Restored {count} client(s).")
        return count

    def focus_client(self, pid: int) -> bool:
        with self._lock:
            c = self.clients.get(pid)
            hwnd = c.hwnd if c else None
        return focus_window(hwnd)

    def close_clients(self, *, selected_only: bool = False, pids: Optional[List[int]] = None) -> int:
        if pids is None:
            with self._lock:
                pids = [
                    pid
                    for pid, c in self.clients.items()
                    if (not selected_only or c.selected)
                ]
        closed = 0
        for pid in pids:
            if close_client_process(pid):
                closed += 1
        self._poll_once()
        self.log(f"Closed {closed} Roblox client(s).")
        return closed

    def run_maintenance_cycle(self, *, selected_only: bool = False) -> None:
        clients = self._to_process_infos(selected_only)
        if not clients:
            self.log("Maintenance skipped: no running Roblox clients.")
            return
        s = self.settings
        pulsed = 0
        for client in clients:
            if client.hwnd:
                send_escape_pulse(client.hwnd, count=s.maintenance_esc_count, delay_sec=0.06)
                pulsed += 1
        self.log(f"Anti-idle maintenance pulsed {pulsed} client(s).")
        if s.trim_after_maintenance:
            self.trim_clients(selected_only=selected_only, force=False)
        self._last_auto_maint_ts = time.time()
