"""Task-owned APFS image harness (packet §7).

Safety contract:
- every image lives beneath a task ``mktemp -d`` root;
- attach uses an explicit ``-mountpoint`` under that root (never an
  automatic ``/Volumes/...`` mount);
- the exact device is captured from ``hdiutil info`` and every
  detach/fill operation must match it — no broad device glob, no sudo;
- on failure the image, mount metadata, and logs are preserved.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path


class ApfsImage:
    def __init__(self, task_root: Path, name: str = "d-vault", size_mb: int = 48) -> None:
        self.task_root = task_root.resolve()
        self.task_root.mkdir(parents=True, exist_ok=True)
        self.image_path = self.task_root / f"{name}.dmg"
        self.mount_point = self.task_root / f"{name}-mount"
        self.device: str | None = None
        self.size_mb = size_mb
        self.log: list[str] = []

    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        proc = subprocess.run(list(args), capture_output=True, text=True, timeout=120)
        self.log.append(f"$ {' '.join(args)}\n  exit={proc.returncode}\n  stdout={proc.stdout.strip()[:400]}\n  stderr={proc.stderr.strip()[:400]}")
        if check and proc.returncode != 0:
            self.preserve()
            raise RuntimeError(f"APFS harness command failed: {args}\n{proc.stderr}")
        return proc

    def create_and_attach(self) -> Path:
        self._run("hdiutil", "create", "-fs", "APFS", "-size", f"{self.size_mb}m",
                  "-volname", "neral-d", str(self.image_path))
        self.mount_point.mkdir(parents=True, exist_ok=True)
        self._run("hdiutil", "attach", str(self.image_path),
                  "-mountpoint", str(self.mount_point))
        self._validate_mount()
        return self.mount_point

    def _validate_mount(self) -> None:
        info = self._run("hdiutil", "info").stdout
        # find the disk image entry then its device + mount path
        blocks = info.split("\n\n")
        for block in blocks:
            if str(self.image_path) in block:
                device_match = re.search(r"/dev/disk\d+s\d+", block)
                mount_match = re.search(r"mount_point\s*:\s*(.+)", block)
                if not device_match or not mount_match:
                    continue
                mount = Path(mount_match.group(1).strip())
                if mount == self.mount_point.resolve():
                    self.device = device_match.group(0)
                    break
        if self.device is None:
            self.preserve()
            raise RuntimeError(f"could not validate exact device for {self.mount_point}")
        # the mount must live beneath the task root
        if not self.mount_point.resolve().is_relative_to(self.task_root):
            self.preserve()
            raise RuntimeError("mount escaped the task root")

    def fill(self, leave_free_mb: float = 0.0) -> Path:
        """Fill the image to (near) exhaustion; returns the filler file."""
        assert self.device is not None, "attach first"
        filler = self.mount_point / "filler.dat"
        block = 1024 * 1024
        with open(filler, "wb") as handle:
            while True:
                try:
                    handle.write(b"\0" * block)
                    handle.flush()
                except OSError:
                    break
            # truncate down to the requested headroom
            if leave_free_mb > 0:
                stat = os_stat(self.mount_point)
                free = stat.f_bavail * stat.f_frsize
                target = int((free - leave_free_mb * 1024 * 1024))
                if target > 0 and target < filler.stat().st_size:
                    handle.truncate(filler.stat().st_size - int(leave_free_mb * 1024 * 1024))
                    handle.flush()
        return filler

    def detach(self, force: bool = False) -> None:
        if self.device is None:
            return
        args = ["hdiutil", "detach", self.device]
        if force:
            args.append("-force")
        try:
            self._run(*args, check=False)
        finally:
            self.device = None

    def preserve(self) -> None:
        marker = self.task_root / "PRESERVED-FAILURE.txt"
        marker.write_text("\n".join(self.log), encoding="utf-8")

    def cleanup(self) -> None:
        self.detach()
        if self.mount_point.exists():
            try:
                shutil.rmtree(self.mount_point)
            except OSError:
                time.sleep(1)
                shutil.rmtree(self.mount_point, ignore_errors=True)
        self.image_path.unlink(missing_ok=True)


def os_stat(path: Path):
    import os

    return os.statvfs(path)
