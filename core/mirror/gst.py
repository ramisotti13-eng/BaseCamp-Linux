"""Reading a PipeWire stream through a kept gst-launch-1.0 child process.

    miss = check()                         # None, or {"missing": [...], "install": {...}}
    cap = GstCapture(fd, node, (800, 240), on_frame, on_end)
    cap.start()                            # raw RGB frames of exactly w * h * 3 bytes on stdout
    cap.stop()

Frames are dropped by videorate before they are converted (a 4K stream at 10
fps costs the pipeline, not Python); Python only masks and diffs 800 x 240.
The PipeWire fd from the portal's OpenPipeWireRemote is handed to the child
(pass_fds) and closed in our process after the start. The child is kept as a
Popen handle and stopped by that handle only (terminate, then kill); nothing
here looks processes up by name.
"""
import logging
import os
import shutil
import subprocess
import threading

from PIL import Image

log = logging.getLogger("basecamp.core.mirror.gst")

ELEMENTS = ("pipewiresrc", "videorate", "videoconvert", "videoscale", "videocrop", "fdsink")
INSTALL = {
    "fedora": "gstreamer1 gstreamer1-plugins-base gstreamer1-plugins-good pipewire-gstreamer",
    "debian": "gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-pipewire",
    "arch": "gstreamer gst-plugins-base gst-plugins-good gst-plugin-pipewire",
    "opensuse": "gstreamer gstreamer-plugins-base gstreamer-plugins-good pipewire-gstreamer",
}
STDERR_KEEP = 4096


def _env():
    from core.platform import launcher
    env = launcher.clean_child_env()
    env["LC_ALL"] = "C"
    return env


def check(which=shutil.which, run=subprocess.run):
    """None when gst-launch-1.0 and every element are there, else
    {"missing": [names], "install": INSTALL}."""
    missing = [p for p in ("gst-launch-1.0", "gst-inspect-1.0") if not which(p)]
    if not missing:
        inspect = which("gst-inspect-1.0")
        env = _env()
        for name in ELEMENTS:
            try:
                r = run([inspect, "--exists", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        stdin=subprocess.DEVNULL, env=env, timeout=3)
                if getattr(r, "returncode", 1) != 0:
                    missing.append(name)
            except (OSError, subprocess.SubprocessError):
                missing.append(name)
    return {"missing": missing, "install": dict(INSTALL)} if missing else None


def target_property(run=subprocess.run):
    """"target-object" when pipewiresrc has it (PipeWire 0.3.40 and newer), else "path"."""
    try:
        r = run(["gst-inspect-1.0", "pipewiresrc"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, env=_env(), timeout=5)
        out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else str(r.stdout or "")
    except (OSError, subprocess.SubprocessError):
        return "path"
    return "target-object" if "target-object" in out else "path"


def pipeline(fd, node, out_size, fps=10, crop=None, src_size=None, target="target-object"):
    """The gst-launch-1.0 argument list. `crop` is (x, y, w, h) of the source
    of size `src_size`."""
    args = ["gst-launch-1.0", "-q", "pipewiresrc", "fd=%d" % fd, "%s=%d" % (target, node),
            "do-timestamp=true", "keepalive-time=1000", "!",
            "videorate", "drop-only=true", "max-rate=%d" % int(fps), "!",
            "videoconvert", "!"]
    if crop and src_size:
        x, y, w, h = crop
        args += ["videocrop", "left=%d" % x, "top=%d" % y, "right=%d" % max(0, src_size[0] - x - w),
                 "bottom=%d" % max(0, src_size[1] - y - h), "!"]
    args += ["videoscale", "add-borders=true", "!",
             "video/x-raw,format=RGB,width=%d,height=%d,pixel-aspect-ratio=1/1" % tuple(out_size), "!",
             "fdsink", "fd=1", "sync=false"]
    return args


class GstCapture:
    def __init__(self, fd, node, out_size, on_frame, on_end, fps=10, crop=None, src_size=None,
                 target="target-object", popen=subprocess.Popen):
        self._fd, self._node, self._size = fd, node, tuple(out_size)
        self._on_frame, self._on_end = on_frame, on_end
        self._fps, self._crop, self._src, self._target = fps, crop, src_size, target
        self._popen = popen
        self._proc = None
        self._reader = None
        self._err = b""
        self._err_lock = threading.Lock()
        self._stopping = False

    def start(self):
        args = pipeline(self._fd, self._node, self._size, self._fps, self._crop, self._src, self._target)
        try:
            self._proc = self._popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     stdin=subprocess.DEVNULL, pass_fds=(self._fd,), env=_env())
        finally:
            try:
                os.close(self._fd)
            except OSError:
                pass
        self._reader = threading.Thread(target=self._read, daemon=True, name="mirror-gst")
        self._reader.start()
        threading.Thread(target=self._drain_err, args=(self._proc,), daemon=True, name="mirror-gst-err").start()

    @property
    def pid(self):
        return getattr(self._proc, "pid", None)

    @property
    def running(self):
        p = self._proc
        return p is not None and not self._stopping and p.poll() is None

    def _drain_err(self, proc):
        try:
            while True:
                chunk = proc.stderr.read(1024) if proc.stderr is not None else b""
                if not chunk:
                    return
                with self._err_lock:
                    self._err = (self._err + chunk)[-STDERR_KEEP:]
        except (OSError, ValueError):
            return

    def _read(self):
        proc, n = self._proc, self._size[0] * self._size[1] * 3
        try:
            while not self._stopping:
                data = proc.stdout.read(n)
                if not data or len(data) < n:
                    break
                try:
                    self._on_frame(Image.frombytes("RGB", self._size, data))
                except Exception:
                    log.exception("mirror frame handler failed")
        except (OSError, ValueError):
            pass
        try:
            rc = proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            rc = proc.poll()
        if self._stopping:
            return
        t = threading.Event()
        t.wait(0.05)                        # let the stderr drainer catch the last words
        with self._err_lock:
            err = self._err.decode("utf-8", "replace")[-300:]
        try:
            self._on_end(rc, err.strip())
        except Exception:
            log.exception("mirror end handler failed")

    def stop(self, timeout=1.0):
        self._stopping = True
        p = self._proc
        if p is not None:
            try:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        try:
                            p.wait(timeout=timeout)
                        except subprocess.TimeoutExpired:
                            pass
            except OSError:
                pass
        r = self._reader
        if r is not None and r is not threading.current_thread():
            r.join(timeout + 1.0)
