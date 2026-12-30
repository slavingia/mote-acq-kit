# mote (acq mixin kit)

Installs [slavingia/mote](https://github.com/slavingia/mote) (MIT), a small
terminal agent, and connects it to the model provider `acq` selected. That is
USAi by default. Opt-in; no published ports.

mote is about 2,300 lines of Python with no dependencies. It has four tools:
`bash`, `read`, `edit` and `mcp`. It keeps its memory and skills as plain files
in `~/.mote`.

**mote has no permission prompts.** Every command the model asks for runs. mote
leaves access control to its environment, so the `acq` sandbox (egress rules,
mounts and credentials) is the only boundary. Do not copy this setup to a host
without one.

## Status

Experimental. The spec, the installer, the launcher and `scripts/verify` are
tested offline, `scripts/verify` against a stand-in for `acq`. The kit has
**not** yet been run in a live `acq` sandbox or against USAi.

## Use

Pin the kit by the full id of a commit of this repository, and give each try a
fresh sandbox name, from a disposable project folder:

```bash
acq create --name mote-test opencode \
  --kit 'git+https://github.com/slavingia/mote-acq-kit.git#ref=<full-commit-id>&dir=acq-kits/mote' .
acq shell mote-test       # then, inside the sandbox:
mote                      # chat; the first run asks who owns the agent
mote -m <id>              # another model from the provider's catalog
mote kit-refresh          # take acq's provider settings again, keeping everything else
```

`opencode` is the sandbox's launch target. mote is a separate program beside it.
`acq exec` has no terminal, so a first run through it needs the owner in the
command:

```bash
acq exec mote-test -- env MOTE_OWNER='Ada Lovelace (Example Agency)' mote 'what is in this folder?'
```

## What it does

1. **At every start**, `mote-install.sh` checks out one pinned commit into
   `~/.local/share/mote/src`. If a checkout that runs is there, it does
   nothing, so the agent's own fixes there are kept. One that can't run is moved
   aside to `src.broken-<time>`, never deleted, and fetched again. A failure
   prints a message and does not stop the sandbox.
2. **On mote's first run**, `~/.local/bin/mote` reads the provider input `acq`
   mounts and sets the defaults of the new `~/.mote/config.json`:

   | Provider input | mote setting |
   |---|---|
   | `openai-compatible` | `provider`: `openai` |
   | `facts.baseUrl` | `base_url` |
   | `facts.keyEnv` | `key` (the variable's name, never its value) |
   | `recommendations.primary`, or the first model | `model` |
   | the other model ids | `models`, for `mote -m <id>` |

   Input that is malformed, or names more than one provider, stops mote with an
   error. So does input that acq has not mounted yet, before mote writes
   anything, so the next run still takes it. An empty `models/providers`
   folder is acq saying it selected no provider, and mote keeps its own
   defaults. After the first run, `config.json` is yours and the kit only
   changes it when you run `mote kit-refresh`, which rewrites the provider
   settings (`provider`, `base_url`, `key`, `model`, `models`) and nothing else.

mote removes the variable named by `key` from the environment of the model's
shell commands and masks its value in their output.

## Egress

`github.com`, for the checkout. The provider's host comes from the provider kit.

## Updating the pin

Change the commit id in `files/home/mote-install.sh` and review mote's
[changes](https://github.com/slavingia/mote/commits/main) between the two. Then
release the kit: a commit here, and testers move to its full id.
`MOTE_KIT_REF` overrides the pin for a trial. A sandbox that already has a
checkout keeps it; recreate the sandbox to update. See
[the decision](docs/decisions/pinned-git-checkout.md).

## Backend parity

Neutral vocabulary only, with no `backend_shortcuts` or `backend_extras`. sbx
and msb mount the provider input at different paths, and both name it in
`ACQ_PROVIDER_INPUT_ROOT`, which is what the kit reads.

## Test

From a clean checkout of this repository:

```bash
python3 -m pip install -r requirements-dev.txt
scripts/get-patterns                     # the shared helpers, pinned, from agentic-coding-patterns
scripts/validate                         # the spec, against the pinned schema
python3 -m pytest -q tests               # offline, as in CI
RUN_ACQ=1 RUN_MODEL=1 acq-kits/mote/scripts/verify
```

`scripts/verify` makes a sandbox with a random name and removes only a sandbox
it made. It waits for the checkout and acq's provider input before mote's first
run, then checks that `config.json` names acq's endpoint, key name and model.
With `RUN_MODEL=1`, mote reads a random value from a file in a disposable home,
and the check passes only if mote exits 0, its session holds a tool call whose
result has the value, and the reply has it too.
