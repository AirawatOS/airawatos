"""Append-only NDJSON ledgers with a sha256 hash chain.

Each line is a JSON object (sorted keys, compact) carrying
  prev  = the chain value of the previous line (or a genesis value), and
  chain = sha256(prev + "\\n" + canonical JSON of the line without "chain").
Any edit, deletion, insertion or reordering of a committed line breaks the chain from that line on.
Files are ordered by name (YYYY-MM-DD / YYYY-Www = write time), so the chain runs across files.
"""
import hashlib
import json
import os

GENESIS = "genesis:p1"


def canonical(rec):
    return json.dumps(rec, sort_keys=True, separators=(",", ":"), allow_nan=False)


def chain_of(prev, rec):
    body = {k: v for k, v in rec.items() if k != "chain"}
    return hashlib.sha256((prev + "\n" + canonical(body)).encode()).hexdigest()


class Ledger:
    def __init__(self, directory, key_fn, genesis=GENESIS):
        self.dir = directory
        self.key_fn = key_fn
        self.genesis = genesis
        os.makedirs(directory, exist_ok=True)
        self.keys = set()
        self.head = genesis
        self.n_lines = 0
        self._load()

    def files(self):
        return sorted(f for f in os.listdir(self.dir) if f.endswith(".ndjson"))

    def _load(self):
        for f in self.files():
            path = os.path.join(self.dir, f)
            with open(path, "rb") as fh:
                data = fh.read()
            if data and not data.endswith(b"\n"):
                # a crash mid-write left a partial (never committed) line: move it aside, keep the log append-only
                cut = data.rfind(b"\n") + 1
                with open(path + ".partial-" + str(len(data)), "wb") as q:
                    q.write(data[cut:])
                with open(path, "r+b") as fh:
                    fh.truncate(cut)
                data = data[:cut]
            for line in data.decode().splitlines():
                rec = json.loads(line)
                if rec.get("prev") != self.head or chain_of(self.head, rec) != rec.get("chain"):
                    raise RuntimeError(f"hash chain broken in {path} at line {self.n_lines + 1}: refusing to append")
                self.head = rec["chain"]
                self.keys.add(self.key_fn(rec))
                self.n_lines += 1

    def append(self, fname, records):
        """Append records (dicts without prev/chain) to fname; skips keys already committed. Returns #written."""
        lines = []
        head = self.head
        new_keys = []
        for rec in records:
            k = self.key_fn(rec)
            if k in self.keys or k in new_keys:
                continue
            rec = dict(rec, prev=head)
            rec["chain"] = chain_of(head, rec)
            head = rec["chain"]
            lines.append(canonical(rec) + "\n")
            new_keys.append(k)
        if not lines:
            return 0
        path = os.path.join(self.dir, fname)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("".join(lines))
            fh.flush()
            os.fsync(fh.fileno())
        self.head = head
        self.keys.update(new_keys)
        self.n_lines += len(lines)
        return len(lines)


def verify(directory, genesis=GENESIS):
    """Returns (ok, n_lines, problem or None)."""
    head = genesis
    n = 0
    for f in sorted(x for x in os.listdir(directory) if x.endswith(".ndjson")):
        with open(os.path.join(directory, f), encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                try:
                    rec = json.loads(line)
                except ValueError:
                    return False, n, f"{f}:{i} not JSON"
                if rec.get("prev") != head:
                    return False, n, f"{f}:{i} prev does not match the previous line's chain"
                if chain_of(head, rec) != rec.get("chain"):
                    return False, n, f"{f}:{i} content does not match its chain hash (edited line)"
                head = rec["chain"]
                n += 1
    return True, n, None


def read_all(directory):
    out = []
    if not os.path.isdir(directory):
        return out
    for f in sorted(x for x in os.listdir(directory) if x.endswith(".ndjson")):
        with open(os.path.join(directory, f), encoding="utf-8") as fh:
            out.extend(json.loads(l) for l in fh if l.strip())
    return out
