"""Simple desktop GUI for grabdrop (used when double-clicking grabdrop.exe)."""

from __future__ import annotations

import os
import random
import string
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

from .gesture import FIST, OPEN, GestureDebouncer
from .hands import GestureCamera
from .relay import DEFAULT_RELAY_URL, run_relay_receiver, send_via_relay


def _random_room() -> str:
    digits = "".join(random.choices(string.digits, k=4))
    return f"DROP{digits}"


class GrabDropApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("grabdrop — Gesture File Transfer")
        self.root.geometry("540x520")
        self.root.configure(bg="#0b1020")
        self.root.resizable(False, False)

        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._file_path = ""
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
            self.root, text="Fist to grab, open hand to drop — works across any network",
            font=("Segoe UI", 10), bg=bg, fg=muted
        ).pack(pady=(0, 12))

        # Room code frame
        rf = tk.Frame(self.root, bg=card, padx=16, pady=12)
        rf.pack(fill="x", padx=20, pady=6)
        tk.Label(rf, text="Room Code (share this between both laptops):",
                 font=("Segoe UI", 10, "bold"), bg=card, fg=fg).pack(anchor="w")
        row = tk.Frame(rf, bg=card)
        row.pack(fill="x", pady=(6, 0))
        self.room_var = tk.StringVar(value=_random_room())
        self.room_entry = tk.Entry(
            row, textvariable=self.room_var, font=("Consolas", 14, "bold"),
            bg="#0b1020", fg=fg, insertbackground=fg, relief="flat", width=18
        )
        self.room_entry.pack(side="left", ipady=6, padx=(0, 8))
        tk.Button(
            row, text="New Code", command=lambda: self.room_var.set(_random_room()),
            bg="#1e293b", fg=fg, relief="flat", padx=10, pady=6, cursor="hand2"
        ).pack(side="left")

        # Actions frame
        af = tk.Frame(self.root, bg=card, padx=16, pady=12)
        af.pack(fill="x", padx=20, pady=6)

        btn_row = tk.Frame(af, bg=card)
        btn_row.pack(fill="x")
        self.recv_btn = tk.Button(
            btn_row, text="Receive Files", command=self._start_receive,
            bg="#16a34a", fg="#ffffff", font=("Segoe UI", 11, "bold"),
            relief="flat", padx=16, pady=10, cursor="hand2"
        )
        self.recv_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

        self.send_btn = tk.Button(
            btn_row, text="Pick File & Send", command=self._start_send,
            bg=accent, fg="#ffffff", font=("Segoe UI", 11, "bold"),
            relief="flat", padx=16, pady=10, cursor="hand2"
        )
        self.send_btn.pack(side="left", expand=True, fill="x", padx=(6, 0))

        opt_row = tk.Frame(af, bg=card)
        opt_row.pack(fill="x", pady=(10, 0))
        self.preview_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opt_row, text="Show webcam preview window", variable=self.preview_var,
            bg=card, fg=muted, selectcolor="#0b1020", activebackground=card,
            activeforeground=fg
        ).pack(side="left")

        self.stop_btn = tk.Button(
            opt_row, text="Stop", command=self._stop_worker, state="disabled",
            bg="#dc2626", fg="#ffffff", relief="flat", padx=12, pady=4, cursor="hand2"
        )
        self.stop_btn.pack(side="right")

        tk.Button(
            opt_row, text="Open Downloads", command=self._open_downloads,
            bg="#1e293b", fg=fg, relief="flat", padx=10, pady=4, cursor="hand2"
        ).pack(side="right", padx=(0, 8))

        # Log box
        lf = tk.Frame(self.root, bg=card, padx=12, pady=10)
        lf.pack(fill="both", expand=True, padx=20, pady=(6, 16))
        self.log_box = scrolledtext.ScrolledText(
            lf, height=10, bg="#0b1020", fg="#cbd5e1", font=("Consolas", 9),
            relief="flat", state="disabled"
        )
        self.log_box.pack(fill="both", expand=True)
        self._log(f"Ready. Relay: {DEFAULT_RELAY_URL}")
        self._log(f"Received files save to: {self._save_dir}")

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
            self.room_entry.configure(state="disabled" if running else "normal")
            self.stop_btn.configure(state="normal" if running else "disabled")
        self.root.after(0, update)

    def _open_downloads(self) -> None:
        os.makedirs(self._save_dir, exist_ok=True)
        os.startfile(self._save_dir)

    def _start_receive(self) -> None:
        room = self.room_var.get().strip().upper()
        if not room:
            messagebox.showwarning("grabdrop", "Enter a Room Code first.")
            return
        self.room_var.set(room)
        self._stop_event.clear()
        self._set_running(True)
        self._log(f"[receive] Listening on room {room} ...")

        def worker():
            try:
                run_relay_receiver(
                    room_code=room,
                    save_dir=self._save_dir,
                    stop_event=self._stop_event,
                    on_receive=lambda p, s: self._log(f"[receive] Saved {os.path.basename(p)} ({s} bytes)"),
                    on_error=lambda e: self._log(f"[receive] error: {e}"),
                )
            finally:
                self._set_running(False)
                self._log("[receive] Stopped.")

        self._worker = threading.Thread(target=worker, daemon=True)
        self._worker.start()

    def _start_send(self) -> None:
        room = self.room_var.get().strip().upper()
        if not room:
            messagebox.showwarning("grabdrop", "Enter the receiver's Room Code first.")
            return
        path = filedialog.askopenfilename(title="Choose a file to send with grabdrop")
        if not path:
            return
        self.room_var.set(room)
        self._stop_event.clear()
        self._set_running(True)
        show = self.preview_var.get()
        self._log(f"[send] File: {os.path.basename(path)} -> Room {room}")
        self._log("[send] Starting webcam... Make a FIST to grab, then OPEN HAND to drop.")

        def worker():
            cam = None
            try:
                cam = GestureCamera(camera_index=0)
                debounce = GestureDebouncer(hold_frames=3)
                state = "IDLE"
                cooldown_until = 0.0
                while not self._stop_event.is_set():
                    pose, _lm, frame = cam.read()
                    stable = debounce.update(pose if pose != "none" else "other")
                    now = time.time()

                    if state == "IDLE" and stable == FIST and now >= cooldown_until:
                        state = "GRABBED"
                        self._log(f"[send] GRABBED {os.path.basename(path)} — open hand to drop!")
                    elif state == "GRABBED" and stable == OPEN:
                        self._log(f"[send] DROP — uploading to room {room} ...")
                        try:
                            res = send_via_relay(room, path)
                            self._log(f"[send] SENT {res['bytes']} bytes!")
                        except Exception as exc:
                            self._log(f"[send] failed: {exc}")
                        state = "IDLE"
                        cooldown_until = time.time() + 3.0

                    if show:
                        cv2 = cam.cv2
                        cv2.putText(
                            frame, f"Room:{room} | {state} | {stable}", (10, 30),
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
