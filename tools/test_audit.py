"""Unit tests for the auditor's own machinery (tools/audit.py), written 18 Nov 2026.

Why: on 17 Nov the full audit built all 260 worktrees before running the first one (8.1 GB, on a disk with 13 GiB
free). macOS made room by removing the local copies of iCloud files that the checks read, the checks waited on
downloads, pressure tests hit the 600 s limit and the run was void (HANDOFF 18, 17 Nov). Gabriel, 18 Nov: "i dont
see any reason why u have to make 260 copies". These tests run audit.main() on a tiny throwaway git repository with
fake mutants and a fake pressure test, and hold the machinery to: at most J copies exist at any moment; each mutant
gets a fresh copy, so no breakage leaks into another; the baseline copy is never broken; a mutation that cannot
apply is INCONCLUSIVE; a failed pressure test stops the mutants still waiting; every copy is removed afterwards,
even when a pressure test raises. No network and no real data: everything lives in temporary folders.

18 Nov, after Astra's first review (two MEDIUM findings on this file): the number of copies is read from git itself
(`git worktree list`, wherever a copy sits) right after each copy is made, since the count can only rise there;
counting folders when a pressure test starts could miss a copy made and removed between two starts, and a negative
control shows the new count catches exactly that. The stopped queue is tested deterministically: the mutants in
flight when the failure surfaces are held until the auditor has shut its queue, and none of the mutants waiting
behind them may start.

18 Nov, after Astra's second review (four MEDIUM findings on tools/audit.py): every copy must come from the commit
the run started on, though HEAD moves mid-run; a later failure must stop the queue at once, even while an earlier
pressure test is still running; a copy git cannot remove must void the run instead of letting more than J exist;
the auditor must leave an unrelated worktree's registration alone (no repository-wide prune).

2 Dec 2026: the doc-drift check that ends every audit read HANDOFF's headings ("Mon 11 Jan") as 2026, and only Sep-Dec,
so from about 8 Jan 2027 it would have warned beside a fresh entry. Known-answer cases now hold it to each heading's own
year across the new year, and past it. Same day, after Astra's review (one HIGH, four MEDIUM, one LOW): a heading whose
weekday fits no year, or two, is not counted and is named, never guessed; a bold sentence is not a heading; a bad or
future status date, or an unreadable HANDOFF, gives a WARN; and the audit still prints RESULT when these checks fail.
After Astra's follow-up (one HIGH, three MEDIUM, one LOW): headings are read only from the dated-entry blocks, in their
full form; the status table is its own heading, once; every line is ASCII; RESULT must be the last line. The HIGH (a
mistyped weekday that fits a later year) cannot be closed while headings carry no year: HANDOFF 18, 2 Dec, for Gabriel.

24 Dec 2026: the full audit of 480 mutants drove this Mac's load to 500 and was stopped (every copy's pressure test
starts six helper programs, about half its processor time and more than half its memory, for six checks). A copy is now
judged first by a light run, without them, where a light run can judge its check; anything a light run does not prove is
run whole, in a fresh copy. The cases below hold that rule. `--full` runs every copy whole, as before; the older cases
use it.

  python tools/test_audit.py
"""
import contextlib
import importlib.util as iu
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from datetime import date
from pathlib import Path

R = Path(__file__).resolve().parent.parent
fails = []


def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if not cond:
        fails.append(name)


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def tiny_repo(tmp):
    """A one-file repository standing in for the project: file.txt reads 'unbroken' at HEAD."""
    repo = Path(tmp) / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "file.txt").write_text("unbroken\n")
    git(repo, "add", "file.txt")
    git(repo, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "init")
    return repo


def live_copies(repo):
    """The worktrees git knows of besides the repository itself, wherever on the disk they sit."""
    return git(repo, "worktree", "list", "--porcelain").count("worktree ") - 1


def run_audit(n_mutants, j, broken=(), raise_at=None, delay=0.05, late_drop=False, hold=False,
              hold_baseline=False, advance=False, stuck_at=None, stale_other=False, add_fails_at=None,
              drop_raises_at=None, drift_stub=None, handoff=None, ascii_out=False, full=True, helper=(), absent=(),
              late=(), survives=(), twin=(), light_raises=False):
    """Run audit.main() with n fake mutants. Each writes its own name into file.txt; the fake pressure test
    FAILs exactly the check named in file.txt. Every copy the auditor makes is counted through git right after it
    is made (max_live), and again whenever a pressure test starts (max_at_start, the first version's count).
    late_drop: a deliberate fault, for the negative control - each worker removes its previous copy only after
    making the next one, so two copies exist for a moment though only one exists whenever a pressure test starts.
    hold: every pressure test but the baseline's and raise_at's waits until the auditor has shut its queue.
    hold_baseline: only the baseline's pressure test waits so (an earlier job still running when a later fails).
    advance: the baseline's pressure test commits a new file, so HEAD moves while the run goes on.
    stuck_at: that mutant's pressure test leaves a folder in its copy that cannot be deleted.
    stale_other: an unrelated worktree, its folder since deleted, is registered in the repository before the run.
    add_fails_at: git fails to add copy number i (an exception, as from a full disk).
    drop_raises_at: removing copy number i raises in its worker (the final clean-up still removes it).
    drift_stub: stands in for the doc-drift checks (by default they give no line); handoff: instead, the real checks
    run over a HANDOFF.md holding this text (2 Dec 2026). ascii_out: the audit prints to a stream that refuses any
    character outside ASCII, as a strict terminal or log would.
    full: every copy runs the whole pressure test (audit.py --full). Otherwise light runs come first, and these name
    the mutants whose check behaves differently in one: helper - a helper judges it, so it FAILs in every light run,
    the unbroken copy's too; absent - only a helper prints its line, so a light run has none; late - its breakage
    shows in a whole run only; survives - it PASSes on its broken copy either way; twin - a whole run prints a second
    line that holds the check's text, a light run does not. light_raises: the unbroken copy's light run times out.
    Returns what was observed; "made" lists the copies asked for, in order, and with add_fails_at or drop_raises_at,
    "stop_at_release" says whether stop was already set when that planted failure left the auditor's lock."""
    spec = iu.spec_from_file_location("audit_under_test", R / "tools/audit.py")
    au = iu.module_from_spec(spec)
    spec.loader.exec_module(au)
    names = [f"mut{k:02d}" for k in range(1, n_mutants + 1)]
    seen = {"max_live": 0, "max_at_start": 0, "runs": [], "light": [], "bases": set(), "marked": 0, "stuck": [],
            "released": [], "made": []}
    lock = threading.Lock()
    released = threading.Event()
    real_make, real_drop = au.make_tree, getattr(au, "drop_tree", None)
    worker = threading.local()

    def mutate_for(name):
        if name in broken:                          # its target text is absent: _sub refuses
            return lambda w: au._sub(w / "file.txt", "text that is not there", name)
        return lambda w: au._sub(w / "file.txt", "unbroken", name)

    def counted_make(*args):
        with lock:
            seen["made"].append(args[1])
        if add_fails_at is not None and args[1] == add_fails_at:
            raise RuntimeError("git worktree add failed (planted)")
        tree = real_make(*args)
        with lock:
            seen["max_live"] = max(seen["max_live"], live_copies(au.ROOT))
        if late_drop and getattr(worker, "previous", None) is not None:
            real_drop(worker.previous)              # the fault: the previous copy goes only now
            worker.previous = None
        return tree

    def raising_drop_tree(tree):
        if (Path(tree).name == f"m{drop_raises_at:02d}" and threading.current_thread() is not threading.main_thread()
                and not seen.get("drop_raised")):
            seen["drop_raised"] = True
            raise OSError("git worktree remove crashed (planted)")
        return real_drop(tree)

    def late_drop_tree(tree):
        if threading.current_thread() is threading.main_thread():
            return real_drop(tree)                  # the auditor's final clean-up stays honest
        worker.previous = tree
        return True

    class WatchedLock:
        """The auditor's _GIT lock, watched (18 Nov 2026, Astra 2's follow-up review): when a planted failure leaves
        the lock, is stop already set? That decides whether another worker could build a copy before the main thread
        saw the failure, whatever the threads' timing; the copies asked for afterwards depend on that timing."""
        def __init__(self):
            self.inner = threading.Lock()

        def __enter__(self):
            self.inner.acquire()
            return self

        def __exit__(self, kind, exc, tb):
            if exc is not None and "(planted)" in str(exc):
                seen["stop_at_release"] = seen["stop"].is_set()
            self.inner.release()
            return False

    real_audit_one = au.audit_one

    def watched_audit_one(base, rev, stop, i, mutate=None, **kw):
        seen["stop"] = stop
        return real_audit_one(base, rev, stop, i, mutate, **kw)

    class HeldPool(au.ThreadPoolExecutor):
        """Lets the held pressure tests go only once shutdown has run, after any cancelling it was asked for."""
        def shutdown(self, wait=True, *, cancel_futures=False):
            super().shutdown(wait=False, cancel_futures=cancel_futures)
            released.set()
            super().shutdown(wait=wait)

    def fake_pressure(tree, light=False):
        tree = Path(tree)
        content = (tree / "file.txt").read_text().strip()
        with lock:
            seen["bases"].add(tree.parent)
            seen["light" if light else "runs"].append(content)
            seen["marked"] += (tree / "marker.txt").exists()
            seen["max_at_start"] = max(seen["max_at_start"], live_copies(au.ROOT))
        if advance and content == "unbroken":       # a commit lands while the audit runs
            (Path(au.ROOT) / "marker.txt").write_text("a later commit\n")
            git(au.ROOT, "add", "marker.txt")
            git(au.ROOT, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "later")
        if stuck_at is not None and content == stuck_at:
            stuck = tree / "stuck"
            stuck.mkdir()
            (stuck / "f").write_text("cannot be deleted while its folder is read-only\n")
            stuck.chmod(0o500)
            with lock:
                seen["stuck"].append(stuck)
        if (hold and content not in ("unbroken", raise_at)) or (hold_baseline and content == "unbroken"):
            got = released.wait(timeout=10)         # False: let go by the timeout, not by the auditor's shutdown
            with lock:
                seen["released"].append(got)
        else:
            time.sleep(delay)
        if (raise_at is not None and content == raise_at) or (light_raises and light and content == "unbroken"):
            raise subprocess.TimeoutExpired("pressure_test.py", 600)
        lines = {}
        for n in names:
            if n in twin and not light:             # printed first, so the auditor's lookup meets it first
                lines[f"check for {n}, as its helper says"] = "FAIL" if content == n else "PASS"
            if light and n in absent:
                continue
            broken_here = content == n and n not in survives and not (light and n in late)
            lines[f"check for {n}"] = "FAIL" if broken_here or (light and n in helper) else "PASS"
        return lines

    with tempfile.TemporaryDirectory() as tmp:
        repo = tiny_repo(tmp)
        head0 = git(repo, "rev-parse", "HEAD").strip()
        other = None
        if stale_other:
            other = Path(tmp) / "other"
            git(repo, "worktree", "add", "--detach", "--quiet", str(other), "HEAD")
            other = other.resolve()
            shutil.rmtree(other)
        au.ROOT = repo
        au.MUTANTS = [(n, f"breaks {n}", mutate_for(n), f"check for {n}") for n in names]
        au.run_pressure = fake_pressure
        au.make_tree = counted_make
        if late_drop:
            au.drop_tree = late_drop_tree
        if drop_raises_at is not None:
            au.drop_tree = raising_drop_tree
        if add_fails_at is not None or drop_raises_at is not None:
            au._GIT, au.audit_one = WatchedLock(), watched_audit_one
        if hold or hold_baseline:
            au.ThreadPoolExecutor = HeldPool
        if handoff is not None:                     # the real doc-drift checks, over this file (2 Dec 2026)
            (repo / "HANDOFF.md").write_text(handoff)
        else:
            au.drift = drift_stub or (lambda: [])
        out = io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict") if ascii_out else io.StringIO()
        errs, err, code = io.StringIO(), None, None
        argv = sys.argv
        sys.argv = ["audit.py", "-j", str(j)] + (["--full"] if full else [])
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errs):
                code = au.main()
        except (Exception, SystemExit) as e:        # a pressure test that raises must surface, as before;
            err = e                                 # SystemExit: the command line was refused
        finally:
            sys.argv = argv
        listing = git(repo, "worktree", "list", "--porcelain")
        seen["worktrees_left"] = listing.count("worktree ") - 1
        seen["other_kept"] = other is not None and any(
            Path(ln[9:]).resolve() == other for ln in listing.splitlines() if ln.startswith("worktree "))
        seen["head_moved"] = git(repo, "rev-parse", "HEAD").strip() != head0
        seen["bases_left"] = [b for b in seen["bases"] if b.exists()]
        for stuck in seen["stuck"]:                 # undo the planted fault, so everything can be deleted
            if stuck.exists():
                stuck.chmod(0o700)
        for b in seen["bases"]:
            shutil.rmtree(b, ignore_errors=True)
    if ascii_out:
        out.flush()
        printed = out.buffer.getvalue().decode("ascii")
    else:
        printed = out.getvalue()
    seen.update(out=printed, stderr=errs.getvalue(), err=err, code=code, names=names)
    return seen


print("=== the auditor builds its copies as it needs them, J at a time (18 Nov 2026) ===")
s = run_audit(8, 2)
check("all eight fake safeguards are proven: 'RESULT: 8 of 8' and exit 0",
      "RESULT: 8 of 8 safeguards proven to fail when broken" in s["out"] and s["code"] == 0)
check(f"at most J=2 copies of the repository exist at once, counted by git after every copy made (saw {s['max_live']})",
      0 < s["max_live"] <= 2)
check("the baseline copy is unbroken and each mutant's copy holds its own breakage and no other",
      sorted(s["runs"]) == sorted(["unbroken"] + s["names"]))
check("every copy is removed afterwards: no worktree record, no temporary folder",
      s["worktrees_left"] == 0 and not s["bases_left"])

s = run_audit(6, 1)
check(f"with J=1, one copy at a time (saw {s['max_live']}) and still 6 of 6",
      s["max_live"] == 1 and "RESULT: 6 of 6 safeguards proven" in s["out"])

print("\n=== negative control: the count sees a copy that outlives the making of the next one ===")
s = run_audit(5, 1, late_drop=True)
check(f"with the fault planted, the count after each copy reads 2 against J=1 (saw {s['max_live']}), "
      f"while a count at each pressure test's start reads 1 (saw {s['max_at_start']})",
      s["max_live"] == 2 and s["max_at_start"] == 1)

print("\n=== every copy comes from the commit the run started on, though HEAD moves meanwhile ===")
s = run_audit(4, 1, advance=True)
check(f"HEAD moved during the run, yet no copy holds the later commit ({s['marked']} did) and the result is 4 of 4",
      s["head_moved"] and s["marked"] == 0 and "RESULT: 4 of 4 safeguards proven" in s["out"])

print("\n=== a mutation that cannot apply is a finding, and its copy is removed too ===")
s = run_audit(5, 1, broken=("mut03",))
check("the unappliable mutant reads INCONCLUSIVE 'could not apply', and the result is 4 of 5 with exit 1",
      "INCONCLUSIVE" in s["out"] and "could not apply" in s["out"] and "mut03" in s["out"]
      and "RESULT: 4 of 5 safeguards proven" in s["out"] and s["code"] == 1)
check("its pressure test never ran (a copy that was not broken proves nothing)", "mut03" not in s["runs"]
      and s["runs"].count("unbroken") == 1)
check(f"its copy is removed at once, not left to the final clean-up: with J=1, never two copies (saw {s['max_live']})",
      s["max_live"] == 1)
check("no copy is left behind", s["worktrees_left"] == 0 and not s["bases_left"])

print("\n=== a pressure test that raises voids the run, stops the queue, and leaves nothing behind ===")
s = run_audit(20, 2, raise_at="mut01", hold=True)
check("the timeout surfaces: no RESULT line is printed, so the push gate refuses",
      isinstance(s["err"], subprocess.TimeoutExpired) and "RESULT:" not in s["out"])
started = set(s["runs"]) - {"unbroken", "mut01"}
check(f"only the J=2 mutants already in flight when it failed may finish; none of the 17 queued behind them "
      f"starts (started besides the baseline and mut01: {sorted(started)})",
      started <= {"mut02", "mut03"} and len(s["runs"]) == len(set(s["runs"])))
check("every copy is removed even so", s["worktrees_left"] == 0 and not s["bases_left"])

s = run_audit(20, 2, raise_at="mut01", hold_baseline=True)
check(f"a later failure stops the queue at once, even while an earlier pressure test is still running: only the "
      f"held baseline and mut01 ran (saw {sorted(set(s['runs']))})",
      set(s["runs"]) <= {"unbroken", "mut01"} and isinstance(s["err"], subprocess.TimeoutExpired)
      and "RESULT:" not in s["out"])
check(f"the failure surfaces at once, not after the earlier test: the auditor shut its queue while the baseline was "
      f"still held (released by that shutdown, not by the test's 10 s timeout: {s['released']})",
      s["released"] == [True])
check("and every copy is removed", s["worktrees_left"] == 0 and not s["bases_left"])

print("\n=== a copy git cannot remove voids the run; the auditor removes only its own copies ===")
s = run_audit(5, 1, stuck_at="mut02")
check(f"the run is void (no RESULT line) and no further copy is made: J=1 held (saw {s['max_live']}), "
      f"nothing ran after mut02 (ran: {s['runs']})",
      s["err"] is not None and "RESULT:" not in s["out"] and s["max_live"] <= 1
      and s["runs"] == ["unbroken", "mut01", "mut02"])
s = run_audit(3, 1, stale_other=True)
check("an unrelated worktree's stale registration is left alone (no repository-wide prune), and the run reads 3 of 3",
      s["other_kept"] and s["worktrees_left"] == 1 and "RESULT: 3 of 3 safeguards proven" in s["out"])

# 18 Nov 2026 (later), Astra 2's review of this file: git failing to add a copy, or a removal that raised, left the
# auditor's lock without setting stop, so another worker could make a copy before the main thread saw the failure;
# and -j 0 silently ran one copy at a time.
print("\n=== a copy git cannot add, or a removal that raises, voids the run before any other copy is made ===")
s = run_audit(6, 1, add_fails_at=2)
check(f"git failing to add mut02's copy voids the run (no RESULT line), and no copy is asked for after it "
      f"(asked for, in order: {s['made']})",
      isinstance(s["err"], RuntimeError) and "RESULT:" not in s["out"] and s["made"] == [0, 1, 2])
check(f"and stop is already set when that failure leaves the auditor's lock, so no worker can build another copy "
      f"first, whatever the threads' timing (saw {s.get('stop_at_release')})", s.get("stop_at_release") is True)
check("and nothing is left behind", s["worktrees_left"] == 0 and not s["bases_left"])
s = run_audit(6, 1, drop_raises_at=1)
check(f"a removal that raises voids the run (no RESULT line), and no copy is asked for after it "
      f"(asked for, in order: {s['made']})",
      isinstance(s["err"], OSError) and "RESULT:" not in s["out"] and s["made"] == [0, 1])
check(f"and stop is already set when that removal's failure leaves the auditor's lock, whatever the threads' timing "
      f"(saw {s.get('stop_at_release')})", s.get("stop_at_release") is True)
check("and the final clean-up still removes that copy", s["worktrees_left"] == 0 and not s["bases_left"])

print("\n=== a copy is judged without the helper programs wherever that is enough (24 Dec 2026) ===")


def verdict(s, name):
    return next((ln.split()[0] for ln in s["out"].splitlines() if f" {name} " in ln), None)


s = run_audit(8, 2, full=False)
check(f"each broken copy is proven by one light run; the unbroken copy is run both ways "
      f"(light: {sorted(s['light'])}, whole: {sorted(s['runs'])})",
      sorted(s["light"]) == sorted(["unbroken"] + s["names"]) and s["runs"] == ["unbroken"]
      and "RESULT: 8 of 8 safeguards proven to fail when broken" in s["out"] and s["code"] == 0)
check(f"at most J=2 copies at once in this mode too (saw {s['max_live']}), and none is left behind",
      0 < s["max_live"] <= 2 and s["worktrees_left"] == 0 and not s["bases_left"])
s = run_audit(3, 1, full=False)
check(f"with J=1, one copy at a time (saw {s['max_live']}) and still 3 of 3",
      s["max_live"] == 1 and "RESULT: 3 of 3 safeguards proven" in s["out"])

s = run_audit(6, 2, full=False, helper=("mut02",), absent=("mut03",), late=("mut04",), survives=("mut05",),
              twin=("mut06",))
check(f"a check a helper judges fails in every light run, so no light run is taken for proof: its copy is run whole, "
      f"once (light: {sorted(s['light'])})",
      "mut02" not in s["light"] and s["runs"].count("mut02") == 1 and verdict(s, "mut02") == "KILLED")
check("nor is one whose line only a helper prints", "mut03" not in s["light"] and s["runs"].count("mut03") == 1
      and verdict(s, "mut03") == "KILLED")
check("nor one whose text names other lines in a whole run than in a light one", "mut06" not in s["light"]
      and s["runs"].count("mut06") == 1 and verdict(s, "mut06") == "KILLED")
check(f"a breakage a light run does not show is run whole, in a fresh copy (copies asked for: {s['made']}), and "
      f"proven there", s["light"].count("mut04") == 1 and s["runs"].count("mut04") == 1 and s["made"].count(4) == 2
      and verdict(s, "mut04") == "KILLED")
check("a check that passes on its broken copy both ways reads SURVIVED, and the audit fails: 5 of 6, exit 1",
      s["light"].count("mut05") == 1 and s["runs"].count("mut05") == 1 and verdict(s, "mut05") == "SURVIVED"
      and "RESULT: 5 of 6 safeguards proven" in s["out"] and s["code"] == 1)
check("the report says how many were proven each way", "1 proven by a light run" in s["out"]
      and "5 judged by the whole pressure test" in s["out"])

s = run_audit(5, 2, full=False, broken=("mut03",))
check("a mutation that cannot apply is INCONCLUSIVE here too, and nothing ran on its copy",
      verdict(s, "mut03") == "INCONCLUSIVE" and "mut03" not in s["light"] + s["runs"]
      and "RESULT: 4 of 5 safeguards proven" in s["out"])
s = run_audit(6, 2, full=False, raise_at="mut01")
check("a light run that times out voids the run: no RESULT line, nothing left behind",
      isinstance(s["err"], subprocess.TimeoutExpired) and "RESULT:" not in s["out"]
      and s["worktrees_left"] == 0 and not s["bases_left"])
s = run_audit(6, 2, full=False, light_raises=True)
check(f"so does the unbroken copy's light run, before any copy is broken (ran: {sorted(set(s['light'] + s['runs']))})",
      isinstance(s["err"], subprocess.TimeoutExpired) and "RESULT:" not in s["out"]
      and set(s["light"] + s["runs"]) == {"unbroken"} and s["worktrees_left"] == 0 and not s["bases_left"])
s = run_audit(4, 2)
check("--full makes no light run at all", s["light"] == [] and sorted(s["runs"]) == sorted(["unbroken"] + s["names"])
      and "RESULT: 4 of 4 safeguards proven" in s["out"])

print("\n=== -j must be 1 or more ===")
for _bad in (0, -2):
    s = run_audit(3, _bad)
    check(f"-j {_bad} is refused before any copy is made (exit {getattr(s['err'], 'code', None)}, copies asked for: "
          f"{s['made']})",
          isinstance(s["err"], SystemExit) and s["err"].code == 2 and s["made"] == [] and "RESULT:" not in s["out"])

print("\n=== the audit's copies never read the licensed lab files ===")
# 18 Nov 2026, Gabriel: "14 gb is atrocious". Every copy's pressure test ran lab/verify_purchases.py over the lab's
# 8,073 licensed files (18.3 GB), so all of them had to stay on the disk through the whole audit while macOS keeps
# 11-14 GiB free by moving iCloud files off it. No verdict depends on them (no mutant names that check), so each
# copy's pressure test runs with VOLREC_LICENSED_DIR naming a folder that does not exist: the check reads SKIP there.
spec = iu.spec_from_file_location("audit_env_under_test", R / "tools/audit.py")
au = iu.module_from_spec(spec)
spec.loader.exec_module(au)
seen = {}


def fake_subprocess_run(args, **kw):
    seen.update(kw, args=args)
    return types.SimpleNamespace(stdout="  PASS  a check\n  FAIL  another\nRESULT: 1 fail, 0 warn\n", returncode=1)


with tempfile.TemporaryDirectory() as tmp:
    tree = Path(tmp) / "m01"
    tree.mkdir()
    au.subprocess = types.SimpleNamespace(run=fake_subprocess_run, TimeoutExpired=subprocess.TimeoutExpired)
    res = au.run_pressure(tree)
    env = seen.get("env") or {}
    lab = Path(env["VOLREC_LICENSED_DIR"]) if env.get("VOLREC_LICENSED_DIR") else None
    check(f"each copy's pressure test runs with VOLREC_LICENSED_DIR naming a folder that does not exist, outside the "
          f"copy and the repository (saw {lab})",
          lab is not None and not lab.exists() and lab != tree and tree not in lab.parents
          and R not in lab.resolve().parents)
    check("the rest of the environment is passed on unchanged",
          bool(env) and {k: v for k, v in env.items() if k != "VOLREC_LICENSED_DIR"}
          == {k: v for k, v in os.environ.items() if k != "VOLREC_LICENSED_DIR"})
    check("its lines are read as before, in the copy, with the 600 s limit",
          res == {"a check": "PASS", "another": "FAIL"} and seen.get("cwd") == tree and seen.get("timeout") == 600)
    # 24 Dec 2026: a light run switches the helper programs off; a whole run switches them on, whatever the shell says.
    outer = os.environ.get("VOLREC_HELPERS")
    os.environ["VOLREC_HELPERS"] = "off"
    try:
        au.run_pressure(tree)
        whole = dict(seen["env"])
        au.run_pressure(tree, light=True)
    finally:
        os.environ.pop("VOLREC_HELPERS") if outer is None else os.environ.update(VOLREC_HELPERS=outer)
    check("a light run has the helper programs off; a whole run never does, even when the shell says off",
          seen["env"].get("VOLREC_HELPERS") == "off" and "VOLREC_HELPERS" not in whole)

print("\n=== the pressure test with its helper programs off can never read as a pass (24 Dec 2026) ===")
# The real lines from the pressure test, run here with a stand-in for starting programs: with VOLREC_HELPERS=off none is
# started and each helper reads as failed with no output, so the check it feeds FAILs and the test cannot end in 0 fail.
_src = (R / "tools/pressure_test.py").read_text()
_block = _src[_src.index("_HELPERS = ("):_src.index("BACKUP_MD5 = ")]


def helpers(value):
    started = []

    class Started:
        args, returncode = ["x"], 0

        def __init__(self, args, **kw):
            started.append(Path(args[1]).name)

        def wait(self): return 0
        def poll(self): return 0

    env = {} if value is None else {"VOLREC_HELPERS": value}
    ns = {"os": types.SimpleNamespace(environ=env), "sys": sys, "tempfile": tempfile, "R": R, "__name__": "helpers",
          "subprocess": types.SimpleNamespace(Popen=Started, CompletedProcess=subprocess.CompletedProcess)}
    exec(compile(_block.replace('@__import__("atexit").register\n', ""), "pressure_test.py", "exec"), ns)
    got = {rel: ns["_result"](rel) for rel in list(ns["_JOBS"]) or ns.get("_HELPERS", ())}
    ns["_reap"]()
    return sorted(started), got


_on, _ = helpers(None)
_off, _got = helpers("off")
check(f"as always, it starts all eight ({', '.join(_on)})", len(_on) == 8 and "panel_health.py" in _on)
check(f"switched off, it starts none (started {len(_off)}), and all eight read as failed, with no output",
      _off == [] and len(_got) == 8 and all(r.returncode == 1 and r.stdout == "" for r in _got.values()))
check("any other value starts them all", len(helpers("on")[0]) == 8 and len(helpers("")[0]) == 8)


# 18 Nov 2026 (later), Astra 2's review: this guard looked for "purchases verified" inside each target, while the
# auditor's find() looks for the target inside the check's label, so a target from the middle of the label passed it.
# Now it reads the label from the pressure test and asks the auditor's own lookup.
_lab_label = next((ln.strip().strip('"),') for ln in (R / "tools/pressure_test.py").read_text().splitlines()
                   if ln.strip().startswith('"lab/ purchases verified:')), "")


def names_lab_check(mutants):
    return any(au.find({_lab_label: "PASS"}, m[3]) is not None for m in mutants)


check(f"no auditor mutant names the check that reads the licensed lab files (in the copies it reads SKIP, so such a "
      f"mutant could never be KILLED); this guard sees one if it is added, by the label's start or by a phrase from "
      f"its middle (label read from the pressure test: {_lab_label[:40]!r}...)",
      _lab_label.startswith("lab/ purchases verified: every used file has data") and not names_lab_check(au.MUTANTS)
      and names_lab_check(au.MUTANTS + [("x", "y", None, "lab/ purchases verified")])
      and names_lab_check(au.MUTANTS + [("x", "y", None, "every used file has data")]))

# 2 Dec 2026: the doc-drift check read every HANDOFF heading as a day and month in 2026, and only Sep-Dec, so from
# about 8 Jan 2027 it would have warned that the newest heading was old beside a fresh one (HANDOFF 18, 2 Dec). Each
# case is worked by hand, its weekdays and ages computed rather than trusted; the clock is held at noon UTC on the
# case's date, and the HANDOFF is a small file in the real one's layout, a weekday-and-date in its paragraphs too.
print("\n=== the doc-drift check gives each HANDOFF heading its own year (2 Dec 2026) ===")


def handoff(headings, status, extra="", before="", after=""):
    """A HANDOFF.md in the real layout: `before` (any text), the dated status table (none if status is None), the block
    of dated entries with one entry per heading, in this order, then `extra`, then the prompt that closes section 18,
    then `after`."""
    table = f"### System status, checked {status} (Mon: all clear)\n\n| what | state |\n|---|---|\n\n" if status else ""
    entries = "".join(f"**{h} (UTC) - what happened**\n\nA paragraph about it, naming Tue 12 Jan in passing.\n\n"
                      for h in headings)
    return ("## 18. Current state\n\n" + before + table + "### Next steps, dated\n\n" + entries + extra
            + "### Prompt for the next session\n\n" + after)


def drift_out(text, today):
    """audit.drift() over a HANDOFF.md holding `text` (bytes are written as they are; None: no file), its clock held
    at `today`: every line it gives, as (level, message) pairs; the exception's name if it raises."""
    spec = iu.spec_from_file_location("audit_drift_under_test", R / "tools/audit.py")
    mod = iu.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class HeldClock(mod.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(today.year, today.month, today.day, 12, tzinfo=tz)

    with tempfile.TemporaryDirectory() as tmp:
        if isinstance(text, bytes):
            (Path(tmp) / "HANDOFF.md").write_bytes(text)
        elif text is not None:
            (Path(tmp) / "HANDOFF.md").write_text(text)
        mod.ROOT, mod.datetime = Path(tmp), HeldClock
        try:
            return mod.drift()
        except Exception as e:
            return type(e).__name__


def on(today):
    """The status table dated today, so its line reads 0 days and the case is about the headings alone."""
    return f"{today.day} {today:%b %Y}"


FRESH_STATUS = ("OK", "HANDOFF's system-status table was last checked 0 days ago")
NONE_READ = ("WARN", "HANDOFF has no dated next-step heading that can be read")


def newest(level, label, age):
    return (level, f"the newest dated next-step heading ({label}) is {age} days old")


def not_counted(*headings):
    return ("WARN", f"{len(headings)} dated heading(s) not counted: no single year from 2026 to today puts the date "
                    f"on or before today, on its weekday: {', '.join(headings)}")


for _what, _headings, _today, _want in [
    ("a heading from January 2027 counts", ["Wed 30 Dec", "Mon 11 Jan"], date(2027, 1, 14),
     [newest("OK", "Mon 11 Jan 2027", 3)]),
    ("a December heading stays 2026 once the year has turned", ["Wed 30 Dec"], date(2027, 1, 2),
     [newest("OK", "Wed 30 Dec 2026", 3)]),
    ("the newest of mixed headings wins, wherever it sits in the file",
     ["Mon 11 Jan", "Tue 5 Jan", "Wed 30 Dec", "Today, Mon 30 Nov"], date(2027, 1, 14),
     [newest("OK", "Mon 11 Jan 2027", 3)]),
    ("a stale file still warns after the new year", ["Wed 30 Dec", "Mon 11 Jan"], date(2027, 1, 25),
     [newest("WARN", "Mon 11 Jan 2027", 14)]),
    ("a heading dated after today is not a fresh entry: it is not counted, and it is named",
     ["Mon 16 Nov", "Mon 7 Dec"], date(2026, 12, 2), [newest("WARN", "Mon 16 Nov 2026", 16), not_counted("Mon 7 Dec")]),
    ("more than a year on, an old heading keeps its own year, as its weekday says (23 Sep 2027 is a Thursday)",
     ["Today, Wed 23 Sep", "Sun 15 Aug"], date(2027, 9, 28), [newest("WARN", "Sun 15 Aug 2027", 44)]),
    ("alone, that old heading reads 370 days old: neither dropped nor moved to 2027 (Astra, 2 Dec)",
     ["Today, Wed 23 Sep"], date(2027, 9, 28), [newest("WARN", "Wed 23 Sep 2026", 370)]),
    ("a weekday slip is not counted, never moved to a year that has the date (11 Jan 2027 is a Monday)",
     ["Sun 11 Jan"], date(2027, 1, 14), [NONE_READ, not_counted("Sun 11 Jan")]),
    ("a Sep 2026 entry mistyped as Monday is not read as 23 Sep 2027, five days old (Astra, 2 Dec)",
     ["Mon 23 Sep"], date(2027, 9, 28), [NONE_READ, not_counted("Mon 23 Sep")]),
    ("a heading whose date and weekday fit no year yet is not read as 31 Dec 2026, two days old (Astra, 2 Dec)",
     ["Fri 31 Dec"], date(2027, 1, 2), [NONE_READ, not_counted("Fri 31 Dec")]),
    ("a heading whose weekday fits two years is not counted: 2 Dec is a Wednesday in 2026 and 2037 (Astra, 2 Dec)",
     ["Wed 2 Dec"], date(2037, 12, 2), [NONE_READ, not_counted("Wed 2 Dec")]),
    ("a date not on the calendar is not counted, and is not a crash that costs the audit its RESULT line",
     ["Thu 31 Sep", "Mon 30 Nov"], date(2026, 12, 2), [newest("OK", "Mon 30 Nov 2026", 2), not_counted("Thu 31 Sep")]),
    ("a HANDOFF with no dated heading warns, instead of saying nothing", [], date(2026, 12, 2), [NONE_READ]),
]:
    _got = drift_out(handoff(_headings, on(_today)), _today)
    check(f"{_what} (today {_today}; saw {_got})", _got == [FRESH_STATUS] + _want)

_got = drift_out(handoff(["Mon 16 Nov"], "2 Dec 2026",
                         "**Wed 2 December** is the deadline.\n\n**Wed 2 Dec** was the plan.\n\n"), date(2026, 12, 2))
check(f"a bold sentence that starts with a date is not an entry heading: the stale file still warns (Astra, 2 Dec; "
      f"saw {_got})", _got == [FRESH_STATUS, newest("WARN", "Mon 16 Nov 2026", 16)])

for _what, _text, _want in [
    ("a bold sentence with a parenthesis is not an entry heading either: the stale file still warns (Astra's "
     "follow-up, 2 Dec)", handoff(["Mon 16 Nov"], "2 Dec 2026", "**Wed 2 Dec (the deadline)** was the plan.\n\n"),
     [FRESH_STATUS, newest("WARN", "Mon 16 Nov 2026", 16)]),
    ("a heading-shaped line outside the dated entries (here, in the prompt) does not count (Astra's follow-up)",
     handoff(["Mon 16 Nov"], "2 Dec 2026", after="**Wed 2 Dec (UTC) - an example of an entry heading**\n"),
     [FRESH_STATUS, newest("WARN", "Mon 16 Nov 2026", 16)]),
    ("the plain form '**Mon 30 Nov - what happened**' counts", handoff([], "2 Dec 2026",
                                                                       "**Mon 30 Nov - what happened**\n\n"),
     [FRESH_STATUS, newest("OK", "Mon 30 Nov 2026", 2)]),
    ("an older form, its bold closed early ('**Fri 25 Sep - done** (...) - ...', as in the real file), counts",
     handoff([], "2 Dec 2026", "**Fri 25 Sep - done** (read that day) - fetch 24 Sep: notes.\n\n"),
     [FRESH_STATUS, newest("WARN", "Fri 25 Sep 2026", 68)]),
    ("a status line quoted mid-sentence is not the table: the stale table still warns (Astra's follow-up)",
     handoff(["Mon 30 Nov"], "20 Nov 2026", before="An example: see ### System status, checked 2 Dec 2026 below.\n\n"),
     [("WARN", "HANDOFF's system-status table was last checked 12 days ago"), newest("OK", "Mon 30 Nov 2026", 2)]),
    ("a five-digit year is not read as its first four digits (Astra's follow-up)", handoff(["Mon 30 Nov"],
                                                                                          "20 Nov 20260"),
     [("WARN", "HANDOFF has no dated system-status table"), newest("OK", "Mon 30 Nov 2026", 2)]),
    ("two status tables: neither is read, and the check says so (Astra's follow-up)",
     handoff(["Mon 30 Nov"], "20 Nov 2026", before="### System status, checked 2 Dec 2026 (an old copy)\n\n"),
     [("WARN", "HANDOFF has 2 dated system-status tables, so none was read"), newest("OK", "Mon 30 Nov 2026", 2)]),
    ("a name outside ASCII ('Déc') is not read as a date, and every line stays ASCII (Astra's follow-up)",
     handoff(["Mon 30 Nov"], "2 Déc 2026", "**Wed 2 Déc (UTC) - update**\n\n"),
     [("WARN", "HANDOFF has no dated system-status table"), newest("OK", "Mon 30 Nov 2026", 2)]),
]:
    _got = drift_out(_text, date(2026, 12, 2))
    check(f"{_what} (saw {_got})", _got == _want)

for _what, _status, _want in [
    ("a status date not on the calendar warns, and the headings are still read (Astra, 2 Dec)", "31 Nov 2026",
     ("WARN", "HANDOFF's system-status table names a date that is not on the calendar (31 Nov 2026)")),
    ("a status date after today warns, instead of reading -3 days as fresh (Astra, 2 Dec)", "5 Dec 2026",
     ("WARN", "HANDOFF's system-status table is dated after today (5 Dec 2026)")),
    ("a status table checked 12 days ago warns, as before", "20 Nov 2026",
     ("WARN", "HANDOFF's system-status table was last checked 12 days ago")),
]:
    _got = drift_out(handoff(["Mon 30 Nov"], _status), date(2026, 12, 2))
    check(f"{_what} (saw {_got})", _got == [_want, newest("OK", "Mon 30 Nov 2026", 2)])

for _what, _text, _error in [
    ("a missing HANDOFF.md warns, instead of costing the audit its RESULT line (Astra, 2 Dec)", None,
     "FileNotFoundError"),
    ("a HANDOFF.md that is not UTF-8 text warns the same way (Astra, 2 Dec)", b"\xff not text\n", "UnicodeDecodeError"),
]:
    _got = drift_out(_text, date(2026, 12, 2))
    check(f"{_what} (saw {_got})",
          _got == [("WARN", f"HANDOFF.md could not be read ({_error}), so its dates were not checked")])

# 2 Dec 2026, Gabriel's choice (option A, after Astra's follow-up): new HANDOFF headings give their year, as
# "**Mon 11 Jan 2027 (UTC) - what happened**" (CLAUDE.md section 4). A heading that gives one is read in that year
# alone: on the calendar, on its weekday, from 1 Sep 2026 to today, or it is not counted and is named on a line of its
# own. A heading without a year keeps the weekday rule above. Every weekday and day count here checked with datetime.


def not_counted_dated(*headings):
    return ("WARN", f"{len(headings)} dated heading(s) giving a year not counted: the date is not on the calendar, "
                    f"not on its weekday, or not from 1 Sep 2026 to today: {', '.join(headings)}")


for _what, _headings, _today, _want in [
    ("a heading that gives its year is read in that year", ["Mon 11 Jan 2027"], date(2027, 1, 14),
     [newest("OK", "Mon 11 Jan 2027", 3)]),
    ("the follow-up's HIGH, closed where the year is given: 'Thu 23 Sep 2026' (a Wednesday) is not read as "
     "23 Sep 2027, five days old", ["Thu 23 Sep 2026"], date(2027, 9, 28),
     [NONE_READ, not_counted_dated("Thu 23 Sep 2026")]),
    ("with its year, a weekday that comes round again is no trouble: 'Wed 2 Dec 2026' read in 2037 is "
     "4018 days old", ["Wed 2 Dec 2026"], date(2037, 12, 2), [newest("WARN", "Wed 2 Dec 2026", 4018)]),
    ("a heading that gives a date after today is not counted, and is named", ["Mon 16 Nov 2026", "Mon 7 Dec 2026"],
     date(2026, 12, 2), [newest("WARN", "Mon 16 Nov 2026", 16), not_counted_dated("Mon 7 Dec 2026")]),
    ("a heading that gives a date not on the calendar is not counted, and is named",
     ["Thu 31 Sep 2026", "Mon 30 Nov 2026"], date(2026, 12, 2),
     [newest("OK", "Mon 30 Nov 2026", 2), not_counted_dated("Thu 31 Sep 2026")]),
    ("a heading that gives a year before the first entry (1 Sep 2026) is not counted, even on its weekday",
     ["Mon 1 Sep 2025"], date(2026, 12, 2), [NONE_READ, not_counted_dated("Mon 1 Sep 2025")]),
    ("headings with and without a year are read together, 'Today, ' too: the newest wins",
     ["Tue 29 Dec 2026", "Wed 30 Dec", "Today, Mon 4 Jan 2027"], date(2027, 1, 5),
     [newest("OK", "Mon 4 Jan 2027", 1)]),
    ("headings of both kinds that are not counted are named, each kind on its own line",
     ["Sun 11 Jan", "Sun 11 Jan 2027", "Mon 11 Jan 2027"], date(2027, 1, 14),
     [newest("OK", "Mon 11 Jan 2027", 3), not_counted("Sun 11 Jan"), not_counted_dated("Sun 11 Jan 2027")]),
]:
    _got = drift_out(handoff(_headings, on(_today)), _today)
    check(f"{_what} (today {_today}; saw {_got})", _got == [FRESH_STATUS] + _want)

# Controls, true before option A and after it: what a heading without a year still does, and two near misses of the
# new form that are not headings.
for _what, _text, _today, _want in [
    ("without a year, the weekday rule stands: 'Thu 23 Sep' on 28 Sep 2027 fits 2027 alone (the follow-up's "
     "HIGH, the reason new headings give their year)", handoff(["Thu 23 Sep"], "28 Sep 2027"), date(2027, 9, 28),
     [FRESH_STATUS, newest("OK", "Thu 23 Sep 2027", 5)]),
    ("a five-digit year is not read as its first four digits: that line is not a heading",
     handoff(["Mon 11 Jan 20270"], "14 Jan 2027"), date(2027, 1, 14), [FRESH_STATUS, NONE_READ]),
    ("a bold sentence that gives a year is not an entry heading: the stale file still warns",
     handoff(["Mon 16 Nov"], "2 Dec 2026", "**Wed 2 Dec 2026 (the deadline)** was the plan.\n\n"),
     date(2026, 12, 2), [FRESH_STATUS, newest("WARN", "Mon 16 Nov 2026", 16)]),
]:
    _got = drift_out(_text, _today)
    check(f"{_what} (saw {_got})", _got == _want)

RESULT_2 ="RESULT: 2 of 2 safeguards proven to fail when broken"


def ends_with_result(s, warned):
    """RESULT is the audit's last printed line, the exit code is the mutants' (0), and a WARN line containing `warned`
    comes before it (Astra's follow-up, 2 Dec 2026: "RESULT" anywhere in the output was not enough)."""
    lines = [ln for ln in s["out"].splitlines() if ln.strip()]
    return (s["err"] is None and s["code"] == 0 and lines[-1:] == [RESULT_2]
            and any("WARN" in ln and warned in ln for ln in lines[:-1]))


def _fault_outside_ascii():
    raise ValueError("a heading named Déc")


s = run_audit(2, 1, drift_stub=lambda: 1 / 0)
check(f"a fault in the doc-drift checks prints as a WARN, and RESULT is still the audit's last line (Astra, 2 Dec; "
      f"err {s['err']!r})", ends_with_result(s, "ZeroDivisionError"))
s = run_audit(2, 1, handoff=handoff(["Mon 30 Nov"], "31 Nov 2026"))
check(f"through the whole audit, a status date not on the calendar gives its WARN line, and RESULT comes last "
      f"(Astra, 2 Dec; err {s['err']!r})",
      ends_with_result(s, "names a date that is not on the calendar (31 Nov 2026)"))
s = run_audit(2, 1, drift_stub=_fault_outside_ascii, ascii_out=True)
check(f"on a log that takes only ASCII, a fault whose message is not ASCII still prints, as a WARN, and RESULT comes "
      f"last (Astra's follow-up; err {s['err']!r})", ends_with_result(s, "ValueError"))
s = run_audit(2, 1, handoff=handoff(["Mon 30 Nov"], "2 Déc 2026", "**Wed 2 Déc (UTC) - update**\n\n"),
              ascii_out=True)
check(f"on a log that takes only ASCII, a HANDOFF with names outside ASCII cannot stop the RESULT line (Astra's "
      f"follow-up; err {s['err']!r})", ends_with_result(s, "no dated system-status table"))

print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
