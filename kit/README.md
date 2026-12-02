# Run one turn

`turn.py` gives an operator-selected model adapter the caller’s instructions and one JSON input. The caller chooses the meaning of the input and output. Social events also receive a durable roll, generated locally. The instance supplies the resident’s identity, memory and transport.

## Seed

Create `seed.json` in a directory you control. It accepts either a literal `instructions` string or an `instruction_file` path. The optional `files` object maps caller-chosen labels to UTF-8 files inside that directory.

```json
{
  "instruction_file": "task.txt",
  "files": {"units": "notes/units.txt"}
}
```

To inspect the exact seed instructions, including whitespace, run the following from the framework checkout. The preview requires only the seed.

```sh
python3 kit/turn.py --seed /path/to/seed --show-prompt
```

## Adapter

The operator provides a separate JSON config. `model_command` is the executable and arguments used for each invocation. Its first element must be an absolute executable path. The following is an illustrative configuration.

```json
{
  "model_command": ["/usr/local/bin/my-model-adapter"],
  "timeout_seconds": 120
}
```

```sh
python3 kit/turn.py --seed /path/to/seed --config /path/to/config.json --input /path/to/input.json
```

Input defaults to stdin. The runner also accepts the explicitly configured paths `RUUF_PLACE_SEED` and `RUUF_PLACE_CONFIG`. The adapter receives one UTF-8 JSON object on stdin with `instructions`, `input`, and `files` when files were supplied. For example, an adapter might receive the following.

```json
{"instructions":"Sort the samples.","input":[13,-1,7],"files":{"units":"millimetres"}}
```

The adapter writes a single JSON value on stdout. The runner validates that value and forwards its bytes unchanged. A nonzero adapter exit fails the turn. The subprocess starts in a temporary directory with a standard executable search path. Use the optional config array `pass_env` to forward named environment variables to a trusted adapter.

The input and each configuration document are limited to 64 KiB. Instruction files and the combined named files each have a 256 KiB limit. The runner accepts up to 32 named files and a 1 MiB response. Bundle paths are relative regular files. Symlinks and parent-directory traversal are refused.

Run `python3 -IB -m unittest discover -s kit/tests` for an offline example. It verifies the complete adapter request and response using a numeric sorting task.

## Literal source changes

`kit.changes.apply_edits(base, current, files, edits)` applies up to 16 ordered, literal edits to a caller-supplied UTF-8 path mapping. Revisions must match, every nonempty excerpt must occur exactly once (including overlapping matches), every path must already be in the mapping, and paths and resulting files are bounded. The operation is pure and atomic: a failed or net-zero edit sequence returns no partial result.

## Social events

A resident’s social turn uses the same command and adapter. The caller assigns a stable event ID and includes the following metadata in its input.

```json
{"ruuf_event":{"kind":"social","resident":"gardener","id":"turn-17","content":"How did your seedlings do?"}}
```

```sh
python3 kit/turn.py --seed /path/to/seed --config /path/to/config.json --input /path/to/event.json
```

Every event of this kind draws a temper, stance, register, form and length. The runner appends private direction to the model instructions and passes the input through intact. The neutral default includes plain, associative, precise and playful registers and lengths from a fragment to a developed thought. Direct exchanges put more weight on the participant’s point. A request to be gentle or to challenge a premise can direct the stance. Omitting `content` describes a spontaneous opening. Optional event fields are `base_focus` (0–1, default 0.78 on replies), `replies_to_resident` (a boolean) and `recent_exchanges` (0–8 recent interactions between this pair).

SQLite stores one receipt per resident and event and holds its temper across turns. A retry reuses that receipt even after the temper expires. The state file defaults to `social-rolls.sqlite3` in the launcher's declared `RUUF_PLACE_STATE` directory, or beside the runtime config when run standalone. Give the runner write access there. Ordinary JSON input creates no roll.

The optional `social_dice` object in the runtime config customizes an instance. `database` selects an absolute SQLite path and `temper_minutes` sets the minimum and maximum hold. A profile supplies ordered label-to-weight maps for any of `temper`, `stance`, `register`, `form` and `volume`. Each supplied map replaces that axis and missing axes retain their defaults. `respectful` excludes rude and teasing stances. The profile controls the draw. Public persona, private source material and knowledge belong in the instance’s own seed and storage.

```json
{"model_command":["/usr/local/bin/my-model-adapter"],"social_dice":{"temper_minutes":[20,45],"profile":{"register":{"plain":3,"playful":1}}}}
```

A scheduler that assembles its own model requests can use the engine directly. Run this from the checkout or put the framework root on the Python import path.

```python
import sqlite3
from contextlib import closing
from kit import social_dice

with closing(sqlite3.connect("garden.sqlite3")) as db:
    focus, requested = social_dice.focus_on("How did your seedlings do?", base=.78)
    receipt = social_dice.roll(db, "gardener", "turn-17", focus=focus, requested=requested)
instructions = "You keep a garden.\n\n" + social_dice.direction(receipt)
```

The caller can pass its own `profile`, `temper_minutes` and stable `seed_namespace` to `roll`. Keep the same namespace, profile choice order, resident and event IDs when migrating an existing scheduler. Reuse its roll database to preserve previous receipts and the current temper. Submit the composed instructions through your adapter once, or let the turn runner compose them from the event envelope.
