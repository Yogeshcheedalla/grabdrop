"""Simple desktop GUI for grabdrop — direct hand-to-hand, no room code required."""

from __future__ import annotations

import os
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, scrolledtext

from .gesture import FIST, OPEN, GestureDebouncer
from .hands import GestureCamera
from .relay import DEFAULT_RELAY_URL, poll_once, run_relay_receiver, send_via_relay

DEFAULT_AIR_ROOM = "AIR"


class GrabDropApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("grabdrop — Direct Hand-to-Hand Transfer")
        self.root.geometry("540x520")
        self.root.configure(bg="#0b1020")
        self.root.resizable(False, False)

        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._save_dir = os.path.join(os.path.expanduser("~"), "Downloads", "grabdrop")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        bg = "#0b1020"
        card = "#131a2e"
        fg = "#eef2ff"
        muted = "#94a3b8"
        accent = "#6366f1"

        tk.Label(
            self.root, text="grabdrop", font=("Segoe UI", 22, "bold"),
            bg=bg, fg=fg
        ).pack(pady=(16, 2))
        tk.Label(
            self.root, text="Direct hand-to-hand: Fist to grab, Open hand on receiver to catch",
            font=("Segoe UI", 10), bg=bg, fg=muted
        ).pack(pady=(0, 12))

        # Main actions card
        af = tk.Frame(self.root, bg=card, padx=16, pady=14)
        af.pack(fill="x", padx=20, pady=6)

        btn_row = tk.Frame(af, bg=card)
        btn_row.pack(fill="x")
        self.recv_btn = tk.Button(
            btn_row, text="Receive (Open Hand)", command=self._start_receive,
            bg="#16a34a", fg="#ffffff", font=("Segoe UI", 11, "bold"),
            relief="flat", padx=16, pady=12, cursor="hand2"
        )
        self.recv_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

        self.send_btn = tk.Button(
            btn_row, text="Pick File & Grab", command=self._start_send,
            bg=accent, fg="#ffffff", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=10, pady=12, cursor="hand2"
        )
        self.send_btn.pack(side="left", expand=True, fill="x", padx=(4, 4))

        self.screen_btn = tk.Button(
            btn_row, text="Grab Screen", command=self._start_send_screen,
            bg="#0284c7", fg="#ffffff", font=("Segoe UI", 10, "bold"),
            relief="flat", padx=10, pady=12, cursor="hand2"
        )
        self.screen_btn.pack(side="left", expand=True, fill="x", padx=(4, 0))

        opt_row = tk.Frame(af, bg=card)
        opt_row.pack(fill="x", pady=(12, 0))
        self.preview_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opt_row, text="Show webcam preview", variable=self.preview_var,
            bg=card, fg=muted, selectcolor="#0b1020", activebackground=card,
            activeforeground=fg
        ).pack(side="left")

        self.no_cam_recv_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opt_row, text="Auto-receive (no camera)", variable=self.no_cam_recv_var,
            bg=card, fg=muted, selectcolor="#0b1020", activebackground=card,
            activeforeground=fg
        ).pack(side="left", padx=(10, 0))

        # Optional channel row (blank = direct hand-to-hand)
        cf = tk.Frame(self.root, bg=card, padx=16, pady=10)
        cf.pack(fill="x", padx=20, pady=6)
        tk.Label(
            cf, text="Optional Private Tag (leave blank for direct hand-to-hand):",
            font=("Segoe UI", 9), bg=card, fg=muted
        ).pack(side="left")
        self.room_var = tk.StringVar(value="")
        self.room_entry = tk.Entry(
            cf, textvariable=self.room_var, font=("Consolas", 11),
            bg="#0b1020", fg=fg, insertbackground=fg, relief="flat", width=12
        )
        self.room_entry.pack(side="right", ipady=3)

        # Controls row
        ctrl = tk.Frame(self.root, bg=bg, padx=20)
        ctrl.pack(fill="x", pady=(4, 2))
        self.stop_btn = tk.Button(
            ctrl, text="Stop", command=self._stop_worker, state="disabled",
            bg="#dc2626", fg="#ffffff", relief="flat", padx=14, pady=5, cursor="hand2"
        )
        self.stop_btn.pack(side="right")
        tk.Button(
            ctrl, text="Open Downloads", command=self._open_downloads,
            bg="#1e293b", fg=fg, relief="flat", padx=12, pady=5, cursor="hand2"
        ).pack(side="right", padx=(0, 8))

        # Log box
        lf = tk.Frame(self.root, bg=card, padx=12, pady=10)
        lf.pack(fill="both", expand=True, padx=20, pady=(4, 16))
        self.log_box = scrolledtext.ScrolledText(
            lf, height=10, bg="#0b1020", fg="#cbd5e1", font=("Consolas", 9),
            relief="flat", state="disabled"
        )
        self.log_box.pack(fill="both", expand=True)
        self._log(f"Ready (no code needed). Relay: {DEFAULT_RELAY_URL}")
        self._log(f"Received files save to: {self._save_dir}")

    def _channel(self) -> str:
        return self.room_var.get().strip().upper() or DEFAULT_AIR_ROOM

    def _log(self, msg: str) -> None:
        def append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.root.after(0, append)

    def _set_running(self, running: bool) -> None:
        def update():
            self.recv_btn.configure(state="disabled" if running else "normal")
            self.send_btn.configure(state="disabled" if running else "normal")
            self.screen_btn.configure(state="disabled" if running else "normal")
            self.room_entry.configure(state="disabled" if running else "normal")
            self.stop_btn.configure(state="normal" if running else "disabled")
        self.root.after(0, update)

    def _open_downloads(self) -> None:
        os.makedirs(self._save_dir, exist_ok=True)
        os.startfile(self._save_dir)

    def _start_receive(self) -> None:
        channel = self._channel()
        self._stop_event.clear()
        self._set_running(True)

        if self.no_cam_recv_var.get():
            self._log("[receive] Auto-receive active (no camera) — waiting for sender's fist...")

            def worker():
                try:
                    run_relay_receiver(
                        room_code=channel,
                        save_dir=self._save_dir,
                        stop_event=self._stop_event,
                        on_receive=lambda p, s: self._log(f"[receive] Caught {os.path.basename(p)} ({s} bytes)"),
                        on_error=lambda e: self._log(f"[receive] error: {e}"),
                    )
                finally:
                    self._set_running(False)
                    self._log("[receive] Stopped.")

            self._worker = threading.Thread(target=worker, daemon=True)
            self._worker.start()
            return

        show = self.preview_var.get()
        self._log("[receive] Webcam active — show an OPEN HAND to catch the file!")

        def cam_worker():
            cam = None
            try:
                cam = GestureCamera(camera_index=0)
                debounce = GestureDebouncer(hold_frames=3)
                cooldown_until = 0.0
                while not self._stop_event.is_set():
                    pose, _lm, frame = cam.read()
                    stable = debounce.update(pose if pose != "none" else "other")
                    now = time.time()

                    if stable == OPEN and now >= cooldown_until:
                        self._log("[receive] OPEN HAND detected — checking for grabbed file...")
                        try:
                            got = poll_once(
                                channel,
                                self._save_dir,
                                on_receive=lambda p, s: self._log(f"[receive] CAUGHT {os.path.basename(p)} ({s} bytes)!"),
                            )
                            if not got:
                                self._log("[receive] Nothing grabbed yet — hold open hand after sender grabs.")
                        except Exception as exc:
                            self._log(f"[receive] error: {exc}")
                        cooldown_until = time.time() + 2.5

                    if show:
                        cv2 = cam.cv2
                        cv2.putText(
                            frame, f"RECEIVE | show OPEN HAND | {stable}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2
                        )
                        cv2.imshow("grabdrop", frame)
                        if cv2.waitKey(1) & 0xFF == ord("q"):
                            self._stop_event.set()
                            break
            except Exception as exc:
                self._log(f"[receive] camera error: {exc}")
            finally:
                if cam is not None:
                    cam.release()
                    if show:
                        cam.cv2.destroyAllWindows()
                self._set_running(False)
                self._log("[receive] Stopped.")

        self._worker = threading.Thread(target=cam_worker, daemon=True)
        self._worker.start()

    def _start_send(self) -> None:
        path = filedialog.askopenfilename(title="Choose a file to grab with grabdrop")
        if not path:
            return
        self._run_send_worker(lambda: path, os.path.basename(path))

    def _start_send_screen(self) -> None:
        def capture_screen() -> str:
            from PIL import ImageGrab

            dest = os.path.join(tempfile.gettempdir(), f"grabdrop-screen-{int(time.time())}.png")
            ImageGrab.grab().save(dest, "PNG")
            return dest

        self._run_send_worker(capture_screen, "current screen")

    def _run_send_worker(self, get_file_fn, label: str) -> None:
        channel = self._channel()
        self._stop_event.clear()
        self._set_running(True)
        show = self.preview_var.get()
        self._log(f"[send] Target: {label}")
        self._log("[send] Make a FIST in front of the webcam to grab & send!")

        def worker():
            cam = None
            try:
                cam = GestureCamera(camera_index=0)
                debounce = GestureDebouncer(hold_frames=3)
                cooldown_until = 0.0
                while not self._stop_event.is_set():
                    pose, _lm, frame = cam.read()
                    stable = debounce.update(pose if pose != "none" else "other")
                    now = time.time()

                    if stable == FIST and now >= cooldown_until:
                        self._log(f"[send] FIST -> GRABBED {label}! Uploading...")
                        try:
                            file_path = get_file_fn()
                            res = send_via_relay(channel, file_path)
                            self._log(f"[send] READY IN AIR ({res['bytes']} bytes) — receiver can catch with OPEN HAND!")
                        except Exception as exc:
                            self._log(f"[send] failed: {exc}")
                        cooldown_until = time.time() + 4.0

                    if show:
                        cv2 = cam.cv2
                        cv2.putText(
                            frame, f"SEND | make FIST to grab | {stable}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2
                        )
                        cv2.imshow("grabdrop", frame)
                        if cv2.waitKey(1) & 0xFF == ord("q"):
                            self._stop_event.set()
                            break
            except Exception as exc:
                self._log(f"[send] error: {exc}")
            finally:
                if cam is not None:
                    cam.release()
                    if show:
                        cam.cv2.destroyAllWindows()
                self._set_running(False)
                self._log("[send] Stopped.")

        self._worker = threading.Thread(target=worker, daemon=True)
        self._worker.start()

    def _stop_worker(self) -> None:
        self._stop_event.set()

    def _on_close(self) -> None:
        self._stop_event.set()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    GrabDropApp(root)
    root.mainloop()
