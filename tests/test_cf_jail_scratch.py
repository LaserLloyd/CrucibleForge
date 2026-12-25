"""deploy/cf-jail.c hands a scratch folder to the jail user without following a link, even one swapped in meanwhile.

The helper is compiled here and run as root of a user namespace (no privilege on the host). Skipped where the host has
no C compiler or allows no such namespace; the container image compiles the same file."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "deploy" / "cf-jail.c"
NS = ["unshare", "--user", "--map-root-user", "--map-auto", "--"]

#: runs as root of the namespace: argv = helper, scratch root, victim file
DRIVER = r"""
import os, stat, subprocess, sys, time
helper, root, victim = sys.argv[1:4]
os.chmod(root, 0o755)
os.chmod(victim, 0o600)
top = os.path.join(root, "work")
os.mkdir(top, 0o700)
os.mkdir(os.path.join(top, "sub"), 0o700)
open(os.path.join(top, "sub", "a.txt"), "w").write("a")
os.symlink(victim, os.path.join(top, "link"))
os.link(victim, os.path.join(top, "hard"))
run = [helper, "/usr/bin/true"]
assert subprocess.run(run, cwd=top).returncode == 0
st = os.stat(os.path.join(top, "sub", "a.txt"))
assert (st.st_uid, stat.S_IMODE(st.st_mode)) == (65534, 0o666), oct(st.st_mode)
st = os.stat(top)
assert (st.st_uid, stat.S_IMODE(st.st_mode)) == (65534, 0o777), oct(st.st_mode)
assert stat.S_IMODE(os.stat(victim).st_mode) == 0o600
pids = []
for n in range(3):              # graded programs that outlived their grader: swap files and links, for ever
    pids.append(os.fork())
    if pids[-1] == 0:
        import ctypes
        libc = ctypes.CDLL(None)
        os.setgid(65534); os.setuid(65534); os.chdir(top)
        os.mkdir(f"d{n}"); os.chdir(f"d{n}")
        for i in range(30):
            open(f"f{i}", "w").close(); os.symlink(victim, f"l{i}")
        pairs = [(f"f{i}".encode(), f"l{i}".encode()) for i in range(30)]
        while True:
            for f, l in pairs:
                libc.renameat2(-100, f, -100, l, 2)         # RENAME_EXCHANGE
try:
    end = time.time() + float(sys.argv[4])
    while time.time() < end:
        subprocess.run(run, cwd=top, stderr=subprocess.DEVNULL)
        st = os.stat(victim)
        if stat.S_IMODE(st.st_mode) != 0o600 or st.st_uid != 0:
            sys.exit("the victim file was opened: " + oct(st.st_mode))
finally:
    for pid in pids:
        os.kill(pid, 9)
"""


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the helper is Linux only")
def test_scratch_is_handed_over_without_following_a_swapped_link(tmp_path):
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc or not shutil.which("unshare"):
        pytest.skip("needs a C compiler and unshare")
    # Ubuntu's AppArmor rule lets the namespace start and then denies it chown, so ask for the chown itself
    probe = tmp_path / "probe"
    probe.touch()
    if subprocess.run([*NS, "chown", "65534:65534", str(probe)], capture_output=True).returncode:
        pytest.skip("needs a user namespace with mapped ids that may chown")
    root, victim, helper = tmp_path / "scratch", tmp_path / "victim", tmp_path / "cf-jail"
    root.mkdir()
    victim.write_text("key", encoding="utf-8")
    subprocess.run([cc, "-O2", "-Wall", "-Wextra", "-Werror", f'-DSCRATCH_ROOT="{root}/"', "-o", str(helper), str(SRC)],
                   check=True)
    for p in [tmp_path, *tmp_path.parents]:
        if p.stat().st_uid != tmp_path.stat().st_uid:
            break
        p.chmod(p.stat().st_mode | 0o011)
    r = subprocess.run([*NS, sys.executable, "-c", DRIVER, str(helper), str(root), str(victim), "3"],
                       capture_output=True, text=True, timeout=60)
    subprocess.run([*NS, "rm", "-rf", str(root)], check=False)       # its files belong to a mapped id
    assert r.returncode == 0, r.stderr[-600:]
