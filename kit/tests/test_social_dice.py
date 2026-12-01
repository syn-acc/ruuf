import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT))
import social_dice


class SocialTurns(unittest.TestCase):
    def test_seeded_receipt_held_temper_and_retry(self):
        with sqlite3.connect(":memory:") as db:
            args = dict(profile={"register": {"pensive": 1}}, focus=.21,
                        temper_minutes=(15, 35), seed_namespace="fixture-v1")
            first = social_dice.roll(db, "tester", "event-a", now=100, **args)
            self.assertEqual(first, {
                "focus": .21, "wild_chance": .711, "stance": "rude", "stance_source": "draw",
                "register": "natural to the exchange", "form": "trace a consequence",
                "volume": "one line", "temper": "quiet", "temper_until": 2043.118027500238,
            })
            held = social_dice.roll(db, "tester", "event-b", now=200, **args)
            self.assertEqual((held["temper"], held["temper_until"]), (first["temper"], first["temper_until"]))
            renewed = social_dice.roll(db, "tester", "event-c", now=3000, **args)
            self.assertGreater(renewed["temper_until"], 3000)
            self.assertEqual(social_dice.roll(db, "tester", "event-a", now=9999), first)

    def test_independent_resident_receives_roll_in_adapter_instructions(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "seed.json").write_text(json.dumps({"instructions": "You keep a garden."}))
            config = root / "adapter.json"
            config.write_text(json.dumps({"model_command": [
                sys.executable, "-IB", "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"
            ]}))
            event = {"kind": "social", "resident": "gardener", "id": "message-7", "content": "go easy on me"}
            payload = {"ruuf_event": event, "question": "Can these two plants share a pot?"}
            result = subprocess.run([sys.executable, "-IB", str(KIT / "turn.py"),
                                     "--seed", str(root), "--config", str(config)],
                                    env={}, input=json.dumps(payload).encode(), capture_output=True, check=True)
            sent = json.loads(result.stdout)
            self.assertEqual(sent["input"], payload)
            self.assertTrue(sent["instructions"].startswith("You keep a garden.\n\n"))
            self.assertIn(social_dice.STANCES["kind"], sent["instructions"])
            with sqlite3.connect(root / "social-rolls.sqlite3") as db:
                stored, = db.execute("SELECT roll FROM resident_rolls WHERE slug=? AND event=?",
                                     ("gardener", "message-7")).fetchone()
            self.assertEqual(json.loads(stored)["stance_source"], "requested")


if __name__ == "__main__":
    unittest.main()
