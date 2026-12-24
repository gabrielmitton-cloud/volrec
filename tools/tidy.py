"""One temporary folder for a whole test run, removed when the run ends (24 Dec 2026).

The test programs made their folders with tempfile.mkdtemp() and nothing removed them: about 50 from each run of the pressure
test and the programs it starts. By 24 December this Mac's temporary folder held some 217,000: 189,492 old and empty, and
the last day's 27,383 with 4.2 GB in them. The disk was 91% full, and a full disk has voided two audits here (HANDOFF 18, 14
and 17 Nov).

    import tidy
    tidy.one_folder()        # before the program's first tempfile call

Every later tempfile folder of the program, and of the programs it starts, is made inside that one.
"""
import atexit
import os
import shutil
import tempfile


def one_folder():
    base = tempfile.mkdtemp(prefix="volrec-test-")
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    tempfile.tempdir = os.environ["TMPDIR"] = base
    return base
