# Reference

The full internals that the `docs/` pages are drawn from. Read them only when
`docs/` does not answer a question.

| File | Holds |
|---|---|
| `TAURUS_BZT_INTERNALS.md` | Taurus 1.17.1 as built into the engine: every executor's keys, defaults, tool versions, and what changes under BlazeMeter |
| `TAURUS_CLOUD_INTERNALS.md` | The engine container around Taurus: launcher, results upload, CA trust, network, secrets, exit codes |

Both were read from BlazeMeter's engine image `v4:2.4.540-reduced` and a live
run on 2026-10-01. They come from the `bzm-opl-gen` project (a generator for
BlazeMeter private locations), so "this project" in them means that
generator, and some links point to its files (`CRANE_INTERNALS.md`,
`LIVE_RIG.md`). Copy them again from that project when it updates them.
