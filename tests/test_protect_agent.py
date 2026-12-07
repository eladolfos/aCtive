"""The PreToolUse hook that keeps user sessions from deleting or changing files of the agent folder (no files touched)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude" / "hooks" / "protect_agent.py"
A = str(ROOT)
S = "/mnt/research/CT25NLO/software"


def B(command):
    return ("Bash", {"command": command})


DENY = [B(f"rm -rf {A}/src"), B("rm -rf $ACTIVE_ROOT"), B('rm "${ACTIVE_ROOT}/VERSION"'), B(f"cd {A} && rm -rf src"),
        B(f"cd {A}; git reset --hard HEAD~1"), B(f"git -C {A} clean -fdx"), B(f"mv {A}/README.md /tmp/x"),
        B(f"echo hi > {A}/VERSION"), B("echo hi >>$ACTIVE_ROOT/x"), B(f"sed -i '' s/a/b/ {A}/AGENTS.md"),
        B(f"find {A}/src -name '*.yml' -delete"), B(f"cp results.txt {A}/src/"), B(f"ls | tee {A}/list.txt"),
        B(f"rsync -a --delete x/ {A}/"), B(f"sudo rm {A}/cteq-active"),
        ("Write", {"file_path": f"{A}/src/core/x.py", "content": ""}), ("Edit", {"file_path": f"{A}/AGENTS.md"}),
        ("NotebookEdit", {"notebook_path": f"{A}/x.ipynb"})]
ALLOW = [B(f"cat {A}/README.md"), B(f"cp {A}/examples/l2_dta.in ."), B("cp $ACTIVE_ROOT/examples/x.in ./x.in"),
         B(f"ls {A} 2>&1 | head > out.txt"), B(f"grep -rn foo {A}/src > found.txt"), B("rm -rf results/old"),
         B(f"{A}/cteq-active update --yes"), B("cteq-active update"), B("active-exp table CT18NNLO --out tabla.md"),
         B(f"python3 {A}/src/core/expdb.py ids all 2>/dev/null"), B("git status"), B(f"cd {A} && git log | head"),
         ("Read", {"file_path": f"{A}/AGENTS.md"})]
# the shared CT25NLO software on HPCC: deletions are refused in every session, copies into it only in user sessions
SHARED_DELETE = [B(f'ssh hpcc.msu.edu "rm -rf {S}/ePump_v2.0"'), B(f"ssh hpcc 'cd /mnt/research/CT25NLO && rm -rf software'"),
                 B(f'ssh hpcc "find {S} -name *.sif -delete"'), B(f"rsync -a --delete x/ hpcc:{S}/ePump_v2.0/"),
                 B(f'ssh hpcc "bash -c \\"mv {S}/ePump_v2.0/src/epump_v2.0.sif /tmp\\""'), B(f"rm -rf {S}"),
                 B(f'ssh hpcc "cd {S}/ePump_v2.0 && git reset --hard"'), ("Edit", {"file_path": f"{S}/ePump_v2.0/run/x.py"})]
SHARED_WRITE = [B(f"scp src/epump/run_epump_C.py hpcc:{S}/ePump_v2.0/"), B(f'ssh hpcc "echo x > {S}/note.txt"')]
SHARED_ALLOW = [B(f'ssh hpcc "ls -l {S}/ePump_v2.0/src"'), B(f'ssh hpcc "sha256sum {S}/ePump_v2.0/src/*.sif"'),
                B(f"active-hpcc connect --folder /mnt/research/CT25NLO"), B('ssh hpcc "rm -rf ~/ePump/runs/old"'),
                B(f"rsync -a hpcc:{S}/ePump_v2.0/run/run_epump_C.py ./")]


class ProtectAgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, tool, args, project=None):
        project = project or self.project
        out = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"tool_name": tool, "tool_input": args, "cwd": project}),
                             stdout=subprocess.PIPE, universal_newlines=True, check=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=project)).stdout
        if not out.strip():
            return "allow"
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(d["hookEventName"], "PreToolUse")
        self.assertRegex(d["permissionDecisionReason"], "agent folder|shared CT25NLO software|work log")
        return d["permissionDecision"]

    def test_user_session(self):
        for tool, args in DENY:
            self.assertEqual(self.decide(tool, args), "deny", args)
        for tool, args in ALLOW:
            self.assertEqual(self.decide(tool, args), "allow", args)
        self.assertEqual(self.decide("Write", {"file_path": os.path.join(self.project, "notes.md")}), "allow")

    def test_relative_path_into_the_agent_folder(self):
        up = os.path.relpath(A, self.project)
        self.assertEqual(self.decide(*B(f"cd {up} && rm x")), "deny")
        self.assertEqual(self.decide(*B(f"rm -r {up}/src")), "deny")

    def test_development_session_is_not_restricted(self):
        for tool, args in DENY[:3] + DENY[-3:-1]:
            self.assertEqual(self.decide(tool, args, project=A), "allow", args)

    def test_shared_software(self):
        for tool, args in SHARED_DELETE + SHARED_WRITE:
            self.assertEqual(self.decide(tool, args), "deny", args)
        for tool, args in SHARED_ALLOW:
            self.assertEqual(self.decide(tool, args), "allow", args)

    def test_shared_software_in_development(self):
        for tool, args in SHARED_DELETE:                      # never deleted, not even while developing aCtive
            self.assertEqual(self.decide(tool, args, project=A), "deny", args)
        for tool, args in SHARED_WRITE:                      # copying run_epump_C.py there is part of development
            self.assertEqual(self.decide(tool, args, project=A), "allow", args)

    def test_worklog(self):
        wl = os.path.join(self.project, "active_worklog")
        for cmd in (f"rm -rf {wl}", "rm -rf active_worklog/2026-12-07_x", 'ssh hpcc "rm -rf ~/active_worklog"',
                    f"mv {wl} /tmp/old", f"echo x >> {wl}/index.tsv", "cd active_worklog && rm index.tsv"):
            self.assertEqual(self.decide(*B(cmd)), "deny", cmd)
            if not cmd.startswith("echo"):                                        # deletions: also while developing
                self.assertEqual(self.decide(*B(cmd), project=A), "deny", cmd)
        self.assertEqual(self.decide("Edit", {"file_path": wl + "/index.tsv"}), "deny")
        for cmd in (f"cat {wl}/index.tsv", "ls active_worklog", 'ssh hpcc "tail ~/active_worklog/index.tsv"',
                    f"cp -r {wl}/2026-12-07_x ./copy"):
            self.assertEqual(self.decide(*B(cmd)), "allow", cmd)

    def test_more_protected_folders(self):
        with tempfile.TemporaryDirectory() as extra:
            out = subprocess.run([sys.executable, str(HOOK)], universal_newlines=True, stdout=subprocess.PIPE,
                                 input=json.dumps({"tool_name": "Bash", "tool_input": {"command": f"rm -r {extra}/x"},
                                                   "cwd": self.project}),
                                 env=dict(os.environ, CLAUDE_PROJECT_DIR=self.project, ACTIVE_PROTECTED=extra)).stdout
            self.assertIn('"deny"', out)

    def test_bad_input_lets_the_call_through(self):
        r = subprocess.run([sys.executable, str(HOOK)], input="not json", stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_registered(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        self.assertTrue(any("protect_agent.py" in h["command"] for e in hooks for h in e["hooks"]))
        self.assertTrue(all(t in hooks[0]["matcher"] for t in ("Bash", "Write", "Edit")))


if __name__ == "__main__":
    unittest.main()
