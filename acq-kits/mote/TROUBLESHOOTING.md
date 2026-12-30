# Troubleshooting — mote kit

## `mote: not installed`

The checkout failed at the last start. The startup output says why, and git's
own output is in the log:

```bash
acq exec <sandbox> -- sh -c 'cat ~/.local/state/mote-kit/install.log'
```

Common causes are an egress policy without `github.com`, and a base image
without git or Python 3.10. Fix the cause and restart the sandbox.

## `mote: cannot use acq's provider input`

The provider kit's facts or catalog are malformed, use a protocol other than
`openai-compatible`, or name more than one provider. mote stops here and does
not guess. Fix the provider kit and recreate the sandbox, or write
`~/.mote/config.json` by hand.

## `mote: acq's provider input is not mounted`

mote's first run came before acq mounted the provider input, or
`ACQ_PROVIDER_INPUT_ROOT` is not set. mote wrote nothing, so run it again once
the input is there. A home made earlier with mote's own defaults is fixed with
`mote kit-refresh`.

## `no owner`

mote's first run had no terminal to ask at. Set `owner` in
`~/.mote/config.json`.

## mote asks for an Anthropic key, or uses an old model list

mote's home was made with no provider input, or before the catalog changed.
Take acq's current provider settings into it, keeping memory, skills and every
other setting:

```bash
acq exec <sandbox> -- mote kit-refresh
```

## The checkout was moved to `src.broken-<time>`

The checkout at the last start could not run: it was cut short, or something
removed part of it. The installer moved it aside and fetched the pin again.
Anything worth keeping in it is still in the folder it names.

## Certificate errors

Behind a TLS-inspecting proxy, add the `zscaler-ca-certificate` kit, or make
sure the backend sets `PROXY_CA_CERT_B64`. The installer builds a bundle from
that variable at each start, and mote uses it unless `SSL_CERT_FILE` is set.
