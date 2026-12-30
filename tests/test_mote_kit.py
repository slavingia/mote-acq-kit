"""Offline tests for the mote kit: its installer, and how it reads acq's provider input."""

from __future__ import annotations

import base64
import json
import os
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "acq-kits/mote"
PATTERNS = ROOT / "vendor/patterns"
INSTALL = KIT / "files/home/mote-install.sh"
LAUNCHER = KIT / "files/home/.local/bin/mote"
VERIFY = KIT / "scripts/verify"
UPSTREAM = "https://github.com/slavingia/mote.git"

# Stands in for mote: a home whose defaults the launcher fills, and a command that prints them.
FAKE_HOME = """
import os
from pathlib import Path
HOME = Path(os.environ.get("MOTE_HOME") or Path(os.environ["HOME"]) / ".mote")
DEFAULTS = {"provider": "anthropic", "model": "x"}
"""
# Like mote: it makes its home from DEFAULTS on the first run. FAKE_MOTE picks how a prompt goes.
FAKE_CLI = """
import json, os, sys
from pathlib import Path
from . import home
def main():
    argv = sys.argv[1:]
    if not (home.HOME / "config.json").exists():
        home.HOME.mkdir(parents=True, exist_ok=True)
        (home.HOME / "config.json").write_text(json.dumps({**home.DEFAULTS, "owner": os.environ.get("MOTE_OWNER", "")}))
    if argv == ["--help"]:
        return print("mote serve")
    if not argv or not argv[0].startswith("Read"):
        return print(json.dumps({"defaults": home.DEFAULTS, "argv": argv, "ca": os.environ.get("SSL_CERT_FILE")}))
    mode, value = os.environ.get("FAKE_MOTE", "good"), Path("value.txt").read_text()
    lines = [{"system": ""}]
    if mode != "no-tool":
        lines += [{"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "read", "input": {}}]},
                  {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": value, "is_error": False}]}]
    (home.HOME / "sessions").mkdir(exist_ok=True)
    (home.HOME / "sessions/20260101-000000-abcd.jsonl").write_text("\\n".join(map(json.dumps, lines)) + "\\n")
    print(value)
    sys.exit(1 if mode == "fails" else 0)
"""


@pytest.fixture
def provider_root(tmp_path):
    """The shipped USAi input, laid out the way acq mounts it."""
    folder = tmp_path / "input/models/providers/usai"
    folder.mkdir(parents=True)
    shutil.copy(PATTERNS / "facts.json", folder / "facts.json")
    shutil.copy(PATTERNS / "model-catalog-snapshot.json", folder / "snapshot.json")
    return tmp_path / "input"


@pytest.fixture
def upstream(tmp_path):
    """A local git repo in place of the real one, and its commit id."""
    repo = tmp_path / "upstream"
    (repo / "mote").mkdir(parents=True)
    (repo / "mote/__init__.py").write_text("")
    (repo / "mote/home.py").write_text(FAKE_HOME)
    (repo / "mote/cli.py").write_text(FAKE_CLI)

    def git(*args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgSign=false"]
        return subprocess.run(
            ["git", "-C", str(repo), *identity, *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "one")
    return repo, git("rev-parse", "HEAD")


def install(home, upstream, **env):
    repo, commit = upstream
    home.mkdir(exist_ok=True)
    redirect = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": f"url.{repo.as_uri()}.insteadOf",
        "GIT_CONFIG_VALUE_0": UPSTREAM,
    }
    return subprocess.run(
        ["sh", str(INSTALL)],
        env={"PATH": os.environ["PATH"], "HOME": str(home), "MOTE_KIT_REF": commit, **redirect, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def launch(home, *args, cwd=None, **env):
    return subprocess.run(
        [sys.executable, "-I", str(LAUNCHER), *args],
        env={"PATH": os.environ["PATH"], "HOME": str(home), **env},
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def edit(provider_root, name, **changes):
    path = provider_root / "models/providers/usai" / name
    path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))


LAUNCHER_CODE = runpy.run_path(str(LAUNCHER))


def defaults(root):
    return LAUNCHER_CODE["provider_defaults"](root)


def test_usai_input_becomes_mote_settings(provider_root):
    got = defaults(provider_root)
    assert got["provider"] == "openai"
    assert got["base_url"] == "https://api.gsa.usai.gov/api/v1"
    assert got["key"] == "USAI_API_KEY"
    catalog = json.loads((provider_root / "models/providers/usai/snapshot.json").read_text())
    assert got["model"] == catalog["recommendations"]["primary"]
    assert {got["model"], *got["models"]} == {m["id"] for m in catalog["models"]}


def test_an_empty_selection_changes_nothing(tmp_path):
    (tmp_path / "models/providers").mkdir(parents=True)
    assert defaults(tmp_path) == {}


def test_a_missing_mount_is_not_an_empty_selection(tmp_path):
    not_mounted = LAUNCHER_CODE["NotMounted"]
    for root in (None, "", tmp_path):
        with pytest.raises(not_mounted):
            defaults(root)


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        ("facts.json", {"apiProtocol": "anthropic"}),
        ("facts.json", {"baseUrl": "http://api.gsa.usai.gov/api/v1"}),
        ("facts.json", {"baseUrl": "https://elsewhere.example/api/v1"}),
        ("facts.json", {"baseUrl": "https://user@api.gsa.usai.gov/api/v1"}),
        ("facts.json", {"keyEnv": "USAI_API_KEY\n"}),
        ("facts.json", {"providerId": "other"}),
        ("facts.json", {"schemaVersion": "acq-provider-facts/v9"}),
        ("snapshot.json", {"models": []}),
        ("snapshot.json", {"recommendations": {"primary": "not-in-the-catalog"}}),
    ],
)
def test_bad_provider_input_is_refused(provider_root, name, changes):
    edit(provider_root, name, **changes)
    with pytest.raises(ValueError):
        defaults(provider_root)


def test_two_providers_are_refused(provider_root):
    providers = provider_root / "models/providers"
    shutil.copytree(providers / "usai", providers / "other")
    with pytest.raises(ValueError, match="more than one provider"):
        defaults(provider_root)


def test_install_then_first_run(tmp_path, upstream, provider_root):
    home, project = tmp_path / "home", tmp_path / "project"
    result = install(home, upstream)
    assert (result.returncode, result.stderr) == (0, "")
    project.mkdir()
    (project / "json.py").write_text("raise SystemExit('the project was imported')")

    result = launch(home, "do", "this", cwd=project, ACQ_PROVIDER_INPUT_ROOT=str(provider_root))
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["argv"] == ["do", "this"]
    assert out["defaults"]["key"] == "USAI_API_KEY"


def test_an_existing_config_is_not_read_over(tmp_path, upstream, provider_root):
    home = tmp_path / "home"
    install(home, upstream)
    (home / ".mote").mkdir()
    (home / ".mote/config.json").write_text("{}")
    edit(provider_root, "facts.json", apiProtocol="anthropic")  # would be refused if it were read
    result = launch(home, ACQ_PROVIDER_INPUT_ROOT=str(provider_root))
    assert json.loads(result.stdout)["defaults"]["provider"] == "anthropic"


def test_bad_input_stops_the_first_run_with_a_message(tmp_path, upstream, provider_root):
    home = tmp_path / "home"
    install(home, upstream)
    (provider_root / "models/providers/usai/facts.json").write_text("[]")
    result = launch(home, ACQ_PROVIDER_INPUT_ROOT=str(provider_root))
    assert result.returncode == 1
    assert "cannot use acq's provider input" in result.stderr
    assert "Traceback" not in result.stderr


def test_a_second_start_keeps_local_work(tmp_path, upstream):
    home = tmp_path / "home"
    install(home, upstream)
    changed = home / ".local/share/mote/src/mote/cli.py"
    changed.write_text("# a fix")
    assert install(home, upstream, MOTE_KIT_REF="0" * 40).returncode == 0
    assert changed.read_text() == "# a fix"


@pytest.mark.parametrize("ref", ["main", "abc123", "0" * 40, "--upload-pack=x"])
def test_a_ref_that_cannot_be_fetched_does_not_stop_the_sandbox(tmp_path, upstream, ref):
    home = tmp_path / "home"
    result = install(home, upstream, MOTE_KIT_REF=ref)
    assert result.returncode == 0
    assert "mote is not available" in result.stderr
    assert not (home / ".local/share/mote/src").exists()
    assert "not installed" in launch(home).stderr


def test_proxy_ca_reaches_mote_and_a_bad_one_is_reported(tmp_path, upstream, provider_root):
    home = tmp_path / "home"
    install(home, upstream, PROXY_CA_CERT_B64=base64.b64encode(b"PROXY CA\n").decode())
    bundle = home / ".local/state/mote-kit/ca-bundle.pem"
    assert bundle.read_text().startswith("PROXY CA\n")
    assert json.loads(launch(home, ACQ_PROVIDER_INPUT_ROOT=str(provider_root)).stdout)["ca"] == str(bundle)

    assert "not valid base64" in install(home, upstream, PROXY_CA_CERT_B64="!!!").stderr
    assert not bundle.exists()


def test_pin_is_a_full_commit_id():
    line = next(x for x in INSTALL.read_text().splitlines() if x.startswith("ref="))
    pin = line.split(":-")[1].rstrip('}"')
    assert len(pin) == 40
    assert set(pin) <= set("0123456789abcdef")


def run_launcher(home, provider, *args, **env):
    return launch(home, *args, **({"ACQ_PROVIDER_INPUT_ROOT": str(provider)} if provider else {}), **env)


def test_a_missing_mount_writes_nothing_and_a_retry_works(tmp_path, upstream, provider_root):
    home = tmp_path / "home"
    install(home, upstream)
    result = run_launcher(home, tmp_path / "not-mounted", "--help")
    assert result.returncode == 1
    assert "not mounted" in result.stderr and "Nothing was written" in result.stderr
    assert not (home / ".mote").exists()

    assert run_launcher(home, provider_root, "--help").returncode == 0
    assert json.loads((home / ".mote/config.json").read_text())["key"] == "USAI_API_KEY"


def test_kit_refresh_rewrites_only_the_provider_settings(tmp_path, upstream, provider_root):
    home = tmp_path / "home"
    install(home, upstream)
    (home / ".mote").mkdir()
    (home / ".mote/config.json").write_text(json.dumps({"provider": "anthropic", "model": "x", "owner": "Ada", "output_cap": 7}))
    result = run_launcher(home, provider_root, "kit-refresh")
    assert result.returncode == 0, result.stderr
    config = json.loads((home / ".mote/config.json").read_text())
    assert (config["provider"], config["key"], config["owner"], config["output_cap"]) == ("openai", "USAI_API_KEY", "Ada", 7)

    before = (home / ".mote/config.json").read_text()
    assert run_launcher(home, tmp_path / "gone", "kit-refresh").returncode == 1
    assert (home / ".mote/config.json").read_text() == before


def test_an_incomplete_checkout_is_moved_aside_not_deleted(tmp_path, upstream):
    home = tmp_path / "home"
    src = home / ".local/share/mote/src"
    (src / "notes").mkdir(parents=True)
    (src / "notes/work.md").write_text("keep me")
    result = install(home, upstream)
    assert result.returncode == 0 and "moved it to" in result.stderr
    assert (src / "mote/cli.py").is_file()
    [aside] = (home / ".local/share/mote").glob("src.broken-*")
    assert (aside / "notes/work.md").read_text() == "keep me"


# A stand-in for acq that runs each `acq exec` on this computer, in a sandbox home under SANDBOX.
FAKE_ACQ = """#!/bin/sh
echo "$*" >> "$ACQ_LOG"
cmd="$1"; shift
case "$cmd" in
  create) [ -n "${FAIL_CREATE:-}" ] && exit 1; exit 0 ;;
  rm) exit 0 ;;
  exec)
    shift; [ "$1" = "--" ] && shift
    if [ "$1" = true ]; then [ -n "${COLLIDE:-}" ]; exit $?; fi
    HOME="$SANDBOX" PATH="$SANDBOX/.local/bin:$PATH" exec "$@" ;;
esac
"""


@pytest.fixture
def fake_acq(tmp_path, upstream, provider_root):
    """A sandbox home with the kit installed, and an `acq` on PATH that runs in it."""
    sandbox, bin_dir = tmp_path / "sandbox", tmp_path / "bin"
    install(sandbox, upstream)
    (sandbox / ".local/bin").mkdir(parents=True)
    shutil.copy(LAUNCHER, sandbox / ".local/bin/mote")
    bin_dir.mkdir()
    (bin_dir / "acq").write_text(FAKE_ACQ)
    (bin_dir / "acq").chmod(0o755)
    log = tmp_path / "acq.log"
    log.touch()
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "SANDBOX": str(sandbox), "ACQ_LOG": str(log),
           "ACQ_PROVIDER_INPUT_ROOT": str(provider_root), "RUN_ACQ": "1", "READY_TIMEOUT": "2", "TMPDIR": str(tmp_path)}
    return env, log


def verify(env, **more):
    return subprocess.run(["bash", str(VERIFY)], env={**env, **more}, capture_output=True, text=True, check=False)


def test_verify_passes_a_real_tool_call(fake_acq):
    env, log = fake_acq
    result = verify(env, RUN_MODEL="1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "the model called a tool, the tool read the file" in result.stdout
    assert "config.json has acq's endpoint, key name and model" in result.stdout
    assert any(line.startswith("rm mote-verify-") for line in log.read_text().splitlines())


@pytest.mark.parametrize(("mode", "why"), [("fails", "mote exited 1"), ("no-tool", "no tool result")])
def test_verify_fails_a_reply_without_a_working_tool(fake_acq, mode, why):
    env, _ = fake_acq
    result = verify(env, RUN_MODEL="1", FAKE_MOTE=mode)
    assert result.returncode == 1, result.stdout
    assert why in result.stdout


def test_verify_fails_when_config_does_not_match_acq(fake_acq, provider_root):
    env, _ = fake_acq
    edit(provider_root, "facts.json", keyEnv="OTHER_KEY")  # mote's config is made from this, so make it disagree after
    sandbox = Path(env["SANDBOX"])
    real = sandbox / ".local/bin/mote"
    real.write_text(real.read_text().replace('"key": facts["keyEnv"]', '"key": "USAI_API_KEY"'))
    result = verify(env)
    assert result.returncode == 1
    assert "does not match acq's provider input" in result.stdout


@pytest.mark.parametrize("case", [{"COLLIDE": "1"}, {"FAIL_CREATE": "1"}])
def test_verify_never_removes_a_sandbox_it_did_not_create(fake_acq, case):
    env, log = fake_acq
    result = verify(env, **case)
    assert result.returncode == 1, result.stdout
    assert not [line for line in log.read_text().splitlines() if line.startswith("rm ")]


def test_verify_names_are_random(fake_acq):
    env, log = fake_acq
    verify(env, FAIL_CREATE="1")
    verify(env, FAIL_CREATE="1")
    names = {line.split()[2] for line in log.read_text().splitlines() if line.startswith("create ")}
    assert len(names) == 2
