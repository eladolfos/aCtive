"""The DragonWell image in use (src/container/dragonwell_images.py, active-dw-image)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("container", "core", "epump")]
import dragonwell_images as di  # noqa: E402
import run_container as rc  # noqa: E402
import runfolder  # noqa: E402


def image(version, date="2026-12-12", changes="x"):
    return {"version": version, "date": date, "sif": "dragonwell_v%s.sif" % version, "sha256": "0" * 64,
            "changes": changes}


BETAS = [image("1.0.2.e"), image("1.0.3.e-beta.1"), image("1.0.3.e-beta.3", changes="-O2"),
         image("1.0.3.e-beta.2")]


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.saved = {k: os.environ.get(k) for k in ("ACTIVE_HOME", "ACTIVE_DW_IMAGES", "ACTIVE_MEMORY_DIR")}
        os.environ["ACTIVE_HOME"] = str(self.dir / "home")                 # never the user's ~/.active
        os.environ["ACTIVE_MEMORY_DIR"] = str(self.dir / "memory")
        self.index = self.dir / "src" / "IMAGES.json"
        self.index.parent.mkdir()
        os.environ["ACTIVE_DW_IMAGES"] = str(self.index)
        self.write(BETAS)

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def write(self, images):
        self.index.write_text(json.dumps({"images": images}))

    def run_cmd(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = di.main(list(argv))
        return code, out.getvalue()

    def test_order_of_versions(self):
        keys = sorted(["1.0.3.e", "1.0.3.e-beta.10", "1.0.3.e-beta.2", "1.0.2.e", "1.1.0.e-beta.1"], key=di.version_key)
        self.assertEqual(keys, ["1.0.2.e", "1.0.3.e-beta.2", "1.0.3.e-beta.10", "1.0.3.e", "1.1.0.e-beta.1"])
        self.assertEqual(di.version_of("/a/dragonwell_v1.0.3.e-beta.3.sif"), "1.0.3.e-beta.3")
        with self.assertRaises(di.ImageError):
            di.version_key("latest")

    def test_no_choice_proposes_the_newest_beta(self):
        images, _ = di.load_index()
        st = di.status(images, di.load_choice())
        self.assertEqual(st["channel"], "beta")                                      # the default channel
        self.assertEqual(st["image"]["version"], "1.0.3.e-beta.3")
        self.assertFalse(st["chosen"])
        self.assertEqual(st["image"]["path"], str(self.index.parent / "dragonwell_v1.0.3.e-beta.3.sif"))
        code, out = self.run_cmd("check")
        self.assertIn("ASK: confirm the DragonWell image 1.0.3.e-beta.3", out)

    def test_newer_image_is_asked_about_never_taken(self):
        self.run_cmd("use", "1.0.3.e-beta.1")
        code, out = self.run_cmd("check")
        self.assertIn("1.0.3.e-beta.1 (beta, 2026-12-12), chosen by the user", out)
        self.assertIn("ASK: a newer DragonWell image is on HPCC: 1.0.3.e-beta.3", out)
        self.assertIn("Changes: -O2", out)
        self.run_cmd("use", "latest")
        code, out = self.run_cmd("check")
        self.assertNotIn("ASK", out)
        self.assertEqual(di.load_choice()["version"], "1.0.3.e-beta.3")

    def test_stable_newer_than_the_betas(self):
        self.run_cmd("use", "1.0.3.e-beta.3")
        self.write(BETAS + [image("1.0.3.e", date="2026-12-20", changes="stable")])
        code, out = self.run_cmd("check")
        self.assertIn("ASK: a newer DragonWell image is on HPCC: 1.0.3.e (stable, 2026-12-20)", out)
        self.assertIn("NOTE: the stable release 1.0.3.e (stable, 2026-12-20) is newer than the newest beta", out)
        self.write(BETAS + [image("1.0.3.e"), image("1.0.4.e-beta.1")])            # a new beta after it: no note
        code, out = self.run_cmd("check")
        self.assertNotIn("NOTE", out)
        self.assertIn("1.0.4.e-beta.1", out)

    def test_stable_channel(self):
        self.run_cmd("channel", "stable")
        images, _ = di.load_index()
        st = di.status(images, di.load_choice())
        self.assertEqual(st["image"]["version"], "1.0.2.e")
        code, out = self.run_cmd("use", "nope.e")
        self.assertEqual(code, 2)

    def test_new_run_folder_gets_the_chosen_image(self):
        self.run_cmd("use", "1.0.3.e-beta.2")
        folder = self.dir / "fit"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            runfolder.new("dragonwell/fit", str(folder))
        sif = rc.read_card(str(folder / "run.in"))["SIF"]
        self.assertEqual(sif, str(self.index.parent / "dragonwell_v1.0.3.e-beta.2.sif"))
        self.assertIn("ASK: a newer DragonWell image", out.getvalue())
        folder2 = self.dir / "fit2"                                                   # --set SIF still wins
        with contextlib.redirect_stdout(io.StringIO()):
            runfolder.new("dragonwell/fit", str(folder2), ["SIF=/x/dragonwell_v1.0.2.e.sif"])
        self.assertEqual(rc.read_card(str(folder2 / "run.in"))["SIF"], "/x/dragonwell_v1.0.2.e.sif")

    def test_no_index_keeps_the_template_image(self):
        os.environ.pop("ACTIVE_DW_IMAGES")                    # no hpcc.json in this ACTIVE_HOME: HPCC is not asked
        folder = self.dir / "chi2"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            runfolder.new("dragonwell/chi2scan", str(folder))
        template = rc.read_card(str(ROOT / "templates" / "dragonwell" / "chi2scan" / "run.in"))["SIF"]
        self.assertEqual(rc.read_card(str(folder / "run.in"))["SIF"], template)
        self.assertIn("no index of images", out.getvalue())

    def test_folder_notice(self):
        old = "/a/dragonwell_v1.0.3.e-beta.1.sif"
        self.assertIn("ASK: this folder uses 1.0.3.e-beta.1", "\n".join(di.folder_notice(old)))
        lines = "\n".join(di.folder_notice(old, same_as="the fit"))
        self.assertIn("NOTE: 1.0.3.e-beta.3", lines)
        self.assertNotIn("ASK", lines)
        self.assertEqual(len(di.folder_notice("/a/dragonwell_v1.0.3.e-beta.3.sif")), 1)


if __name__ == "__main__":
    unittest.main()
