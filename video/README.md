# Explainer video

A two-minute, silent video of what the simulator is and does, made with [Remotion](https://www.remotion.dev/) (free for
individuals and small teams; check its licence before other use).

The figures come from the simulator and the screens from the running systems, so they are generated, not committed.
From the repository root, with ERPNext and the mail server holding a run (docs/experiments.md):

```bash
(cd video && npm install)
uv run python video/scripts/data.py                                    # a few minutes, no ERPNext needed
uv run python video/scripts/mail.py
node --env-file=infra/erpnext/.env video/scripts/capture.mjs           # needs Google Chrome
(cd video && npx remotion render Explainer out/explainer.mp4)
```

`npx remotion studio` in `video/` previews it while editing.
