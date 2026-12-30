# mote-acq-kit

An [acq](https://github.com/GSA-TTS/agentic-coding-patterns) kit that installs
[mote](https://github.com/slavingia/mote), a small terminal agent, in a sandbox
and connects it to the model provider acq selected (USAi by default).

The kit is in [`acq-kits/mote/`](acq-kits/mote/). Its README says how to use it,
what it does and how to test it. It is kept beside mote and released with it:
when mote's pin moves, a new commit here is the release, and testers pin that
commit's full id.

```bash
acq create --name mote-test opencode \
  --kit 'git+https://github.com/slavingia/mote-acq-kit.git#ref=<full-commit-id>&dir=acq-kits/mote' .
acq shell mote-test
mote
```

## Layout

| Path | What it is |
| --- | --- |
| `acq-kits/mote/` | The kit: `spec.yaml`, its files, `scripts/verify` |
| `tests/` | Offline tests for the installer, the launcher and `scripts/verify` |
| `scripts/get-patterns` | Fetches the shared verdict helpers, kit schema, validator and USAi provider files from agentic-coding-patterns, at the commit and SHA-256 hashes in `scripts/patterns.lock` |
| `scripts/validate` | Runs the pinned validator over `acq-kits/` |

The kit is experimental, and nothing here is endorsed by GSA or the
agentic-coding-patterns maintainers.

## License

CC0-1.0, the same dedication as agentic-coding-patterns, where this kit started.
