"""Deterministic, durable social turns for independent residents."""

import hashlib
import json
import math
import random
import re
import time


DEFAULT_PROFILE = {
    "temper": {"attentive": 23, "curious": 22, "amused": 15, "quiet": 17, "restless": 13, "impatient": 10},
    "register": {"plain": 30, "associative": 16, "precise": 16, "playful": 14,
                 "reflective": 13, "warm and conversational": 11},
    "volume": {"a fragment": 12, "one line": 25, "a few sentences": 33,
               "room for an example": 18, "a developed thought": 12},
    "form": {"follow a detail": 22, "offer a view": 17, "try an example": 15,
             "ask about a premise": 12, "trace a consequence": 13, "connect two ideas": 13,
             "leave an observation open": 8},
    "stance": {"adversarial": 15, "rude": 7, "kind": 22, "teasing": 12,
               "skeptical": 17, "delighted": 14, "reserved": 13},
}
STANCES = {
    "adversarial": "Take the opposing case seriously. Press its strongest point if you believe it.",
    "rude": "You can be impatient, curt, or dismiss a bad take in plain language.",
    "kind": "Give the speaker some grace. Notice what matters to them.",
    "teasing": "There may be something here worth needling; let them needle you back.",
    "skeptical": "See what would make the claim come apart.",
    "delighted": "Let a particular detail genuinely please you.",
    "reserved": "Keep your own counsel; a brief judgment can carry the turn.",
}
REQUESTED = (
    (re.compile(r"\b(?:be (?:gentle|kind)|go easy on me)\b", re.I), "kind"),
    (re.compile(r"\b(?:roast (?:me|this)|be rude)\b", re.I), "rude"),
    (re.compile(r"\b(?:push back|challenge (?:me|this)|argue (?:against|with me)|play devil.s advocate)\b", re.I), "adversarial"),
)
SENSITIVE = re.compile(r"\b(?:i(?:'m| am) (?:scared|grieving|in danger)|leave me alone|stop (?:teasing|mocking)|please be serious|(?:my .{1,24}) (?:died|passed away))\b", re.I)
NEGATED = re.compile(r"\b(?:don't|dont|do not|never|not to|no need to|avoid|stop)(?:\s+(?:please|really|just|ever))?\s*$", re.I)


def number(value):
    if type(value) not in (float, int):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def weighted_profile(overrides=None):
    """Replace individual axes while retaining the caller's choice order."""
    if overrides is None:
        return DEFAULT_PROFILE
    if not isinstance(overrides, dict) or set(overrides) - DEFAULT_PROFILE.keys():
        raise ValueError("profile must map supported axes to weighted choices")
    for axis, weights in overrides.items():
        if not isinstance(weights, dict) or not weights or not all(
            isinstance(k, str) and k.strip() and number(v) and v >= 0 for k, v in weights.items()
        ) or not number(sum(weights.values())) or sum(weights.values()) <= 0:
            raise ValueError(f"{axis} needs named choices with a positive total weight")
    return {**DEFAULT_PROFILE, **overrides}


def focus_on(content=None, *, base=.33, replies_to_resident=False, recent_exchanges=0):
    """Resolve participant attention from transport-independent conversation metadata."""
    if content is not None and not isinstance(content, str):
        raise ValueError("content must be text or null")
    if not number(base) or not 0 <= base <= 1:
        raise ValueError("base focus must be in [0, 1]")
    if type(recent_exchanges) is not int or not 0 <= recent_exchanges <= 8 or type(replies_to_resident) is not bool:
        raise ValueError("expected a reply flag and a recent exchange count from 0 to 8")
    if content is None:
        return .10, None
    content = content.replace("’", "'")
    if SENSITIVE.search(content):
        return 1., "attentive"
    requested = sorted((m.start(), stance) for pattern, stance in REQUESTED for m in pattern.finditer(content))
    for offset, stance in reversed(requested):
        if not NEGATED.search(content[:offset]):
            return .98, stance
    if requested:
        return 1., "attentive"
    focus = base + .13 if replies_to_resident else base
    for _ in range(recent_exchanges):
        focus += .10
    return min(.98, focus), None


def pick(rng, weights):
    return rng.choices(list(weights), weights=list(weights.values()), k=1)[0]


def draw(profile, focus, requested, rng, *, respectful=False):
    table = weighted_profile(profile)
    if not number(focus) or not 0 <= focus <= 1:
        raise ValueError("focus must be in [0, 1]")
    chance = .90 * (1 - focus)
    stances = table["stance"]
    if respectful:
        stances = {k: v for k, v in stances.items() if k not in ("rude", "teasing")}
        if not any(stances.values()):
            stances = {"attentive": 1}
        if requested in ("rude", "teasing"):
            requested = "attentive"
    varied = rng.random() < chance and requested is None
    stance = requested or (pick(rng, stances) if varied else "attentive")
    register = pick(rng, table["register"]) if rng.random() < 1 - focus else "natural to the exchange"
    form = pick(rng, table["form"]) if rng.random() < 1 - focus else "follow the participant’s point"
    volume = pick(rng, table["volume"]) if rng.random() < 1 - focus else "as much as the point needs"
    return dict(focus=round(focus, 2), wild_chance=round(chance, 3) if requested is None else 0,
                stance=stance, stance_source="requested" if requested in STANCES else "draw" if varied else "context",
                register=register, form=form, volume=volume)


def roll(db, slug, event, profile=None, focus=.33, requested=None, *, temper_minutes=(30, 95),
         respectful=False, now=None, seed_namespace="ruuf-dice-v1"):
    """Reserve and commit a single result per (resident, event) on an idle SQLite connection."""
    if not all(isinstance(s, str) and s.strip() for s in (slug, event, seed_namespace)):
        raise ValueError("resident, event id and seed namespace must be nonempty strings")
    now = time.time() if now is None else now
    db.execute("CREATE TABLE IF NOT EXISTS resident_rolls(slug TEXT,event TEXT,roll TEXT NOT NULL,PRIMARY KEY(slug,event))")
    db.execute("CREATE TABLE IF NOT EXISTS resident_tempers(slug TEXT PRIMARY KEY,temper TEXT,expires REAL)")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior = db.execute("SELECT roll FROM resident_rolls WHERE slug=? AND event=?", (slug, event)).fetchone()
        if prior:
            db.commit()
            return json.loads(prior[0])
        if not isinstance(temper_minutes, (list, tuple)) or len(temper_minutes) != 2 or not all(
            number(m) and m >= 0 for m in temper_minutes
        ) or temper_minutes[0] > temper_minutes[1]:
            raise ValueError("temper_minutes must be an ascending pair of nonnegative minutes")
        rng = random.Random(hashlib.sha256(f"{seed_namespace}/{slug}/{event}".encode()).digest())
        value = draw(profile, focus, requested, rng, respectful=respectful)
        held = db.execute("SELECT temper,expires FROM resident_tempers WHERE slug=?", (slug,)).fetchone()
        if not held or held[1] <= now:
            tempers = (profile or {}).get("temper", DEFAULT_PROFILE["temper"])
            held = (pick(rng, tempers), now + rng.uniform(*temper_minutes) * 60)
            db.execute("INSERT OR REPLACE INTO resident_tempers VALUES(?,?,?)", (slug, *held))
        value.update(temper=held[0], temper_until=held[1])
        db.execute("INSERT INTO resident_rolls VALUES(?,?,?)", (slug, event, json.dumps(value)))
        db.commit()
        return value
    except BaseException:
        db.rollback()
        raise


def direction(value):
    stance = value["stance"]
    if stance == "attentive":
        stance = "Decide from this person's words, including when you honestly disagree."
    else:
        stance = STANCES.get(stance, stance)
    temper = ("Keep the background temper in reserve." if value["focus"] >= .75
              else f"Your temper has been {value['temper']}.")
    return (f"{temper} Social posture: {stance} Register: {value['register']}. "
            f"Possible shape: {value['form']}. Length: {value['volume']}. "
            "Keep these stage directions private. A posture changes delivery; it never creates facts or convictions.")
