# Explainer video

A two minute, silent video of what the simulator is, what it has shown so far and how to try it, made with [Remotion](https://www.remotion.dev/) (free for
individuals and small teams; check its licence before other use).

The figures come from the simulator and the screens from the running systems, so they are generated, not committed.
From the repository root, with ERPNext and the mail server holding a run (docs/experiments.md):

```bash
(cd video && npm install)
uv run python -m opslab.validation.line stations                       # once, about 100 minutes
uv run python video/scripts/data.py                                    # a minute, no ERPNext needed
uv run python video/scripts/mail.py
node --env-file=infra/erpnext/.env video/scripts/capture.mjs           # needs Google Chrome
(cd video && npx remotion render Explainer out/explainer.mp4)
```

The 3D footage is taken from Open Industry Project (docs/factory.md). Open a copy of the line with a debugging port, run
the script from a second terminal (about six minutes, the window must stay open) and close the app:

```bash
cp -r factory/l2 /tmp/l2-video
(cd ../open-industry-project/apps/desktop &&
  OIP_DESKTOP_PROD=1 ./node_modules/electron/dist/electron --remote-debugging-port=9333 . /tmp/l2-video)
node video/scripts/line3d.mjs                                           # needs ffmpeg
```

`npx remotion studio` in `video/` previews it while editing.
