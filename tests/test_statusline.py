"""The status line (.claude/statusline.sh): the 'HPCC connected' and 'HPCC software' indicators, with a fake ssh."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FAKE_SSH = """#!/bin/bash
# -O check: is the connection open?  Anything else: the remote 'test' of the software folder.
for a in "$@"; do [ "$a" = "-O" ] && exit $FAKE_CONNECTED; done
echo "$@" >> "$FAKE_LOG"
exit $FAKE_SOFTWARE
"""


class StatusLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "bin").mkdir()
        (self.tmp / "bin" / "ssh").write_text(FAKE_SSH)
        (self.tmp / "bin" / "ssh").chmod(0o755)
        self.home = self.tmp / "active_home"
        self.home.mkdir()
        (self.home / "hpcc.json").write_text('{\n "folder": "/mnt/research/CT25NLO",\n'
                                             ' "sif": "/mnt/research/CT25NLO/software/e.sif"\n}\n')
        self.log = self.tmp / "ssh.log"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def line(self, connected, software):
        env = dict(os.environ, PATH="%s:%s" % (self.tmp / "bin", os.environ["PATH"]), ACTIVE_HOME=str(self.home),
                   CLAUDE_PROJECT_DIR=str(self.tmp), FAKE_CONNECTED=str(connected), FAKE_SOFTWARE=str(software),
                   FAKE_LOG=str(self.log))
        return subprocess.run(["bash", str(ROOT / ".claude" / "statusline.sh")], input="{}", env=env,
                              stdout=subprocess.PIPE, universal_newlines=True, timeout=10).stdout

    def wait_cache(self, state):
        for _ in range(50):                              # the check runs in the background
            if (self.home / "hpcc_software").is_file() and \
                    (self.home / "hpcc_software").read_text().split()[-1] == state:
                return
            time.sleep(0.1)
        self.fail("no '%s' in the software cache" % state)

    def test_not_connected(self):
        out = self.line(1, 0)
        self.assertIn("HPCC not connected", out)
        self.assertIn("HPCC software: unknown", out)
        self.assertFalse(self.log.exists())               # nothing is asked of HPCC

    def test_connected_with_software(self):
        out = self.line(0, 0)
        self.assertIn("HPCC connected", out)
        self.assertIn("HPCC software: checking", out)     # the first time, while the check runs
        self.wait_cache("ok")
        self.assertIn("test -r '/mnt/research/CT25NLO/software/e.sif'", self.log.read_text())
        out = self.line(0, 0)
        self.assertIn("HPCC software", out)
        self.assertNotIn("checking", out)
        self.assertEqual(len(self.log.read_text().splitlines()), 1)   # cached: not asked again within 5 minutes

    def test_connected_without_software(self):
        self.line(0, 1)
        self.wait_cache("no")
        self.assertIn("no HPCC software access", self.line(0, 1))


if __name__ == "__main__":
    unittest.main()
