"""Runs the runner once under a Python audit hook and reports every write-mode open / rename / mkdir / socket event."""
import json, os, sys

events = []
ACTIVE = [True]


def hook(ev, args):
    if not ACTIVE[0]:
        return
    if ev == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        wr = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND))
        if wr and isinstance(path, (str, bytes, os.PathLike)):
            events.append(["write", os.fsdecode(path)])
    elif ev in ("os.rename", "os.replace"):
        events.append(["write", os.fsdecode(args[1])])
    elif ev in ("os.mkdir", "os.remove", "os.truncate"):
        if isinstance(args[0], (str, bytes, os.PathLike)):
            events.append(["write", os.fsdecode(args[0])])
    elif ev.startswith(("socket.", "urllib.", "http.client")) or ev in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"):
        events.append(["net_or_proc", ev])


sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from p1runner import runner  # noqa: E402

sys.addaudithook(hook)
runner.main(["--in", sys.argv[1], "--out", sys.argv[2]])
sys.stdout.flush()
ACTIVE[0] = False                     # stop recording: the harness now writes its own report
open(sys.argv[3], "w").write(json.dumps(events))
