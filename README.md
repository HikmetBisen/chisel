# Chisel

**Describe a part. Get a printable one.**

Chisel turns plain English into real, manufacturable CAD geometry. You type
*"a bracket: 60×40×5mm L-plate, two 6mm bolt holes per leg"* — it writes
parametric [CADQuery](https://cadquery.readthedocs.io) code, executes it against
the OpenCascade kernel, and hands back an STL you can send straight to a printer
or CNC. Then you keep talking to it: *"make the walls 3mm"*, *"add a fillet"*.

This is not an image of a part. It is a B-rep solid built by the same geometry
kernel FreeCAD and Onshape use, exported as watertight mesh.

## Why this exists

Text-to-image is solved. Text-to-*geometry* mostly isn't — and geometry is what
you need to actually make something. CAD has a brutal learning curve that keeps
people with good ideas out of physical prototyping. Chisel removes the CAD
software from the loop without removing the CAD.

## How it works

```
prompt ──► Claude Opus 5 ──► CADQuery script ──► OpenCascade kernel ──► STL ──► three.js
              ▲                                        │
              └──────────── traceback on failure ──────┘
```

The interesting part is the feedback loop. LLMs write plausible-but-invalid CAD
constantly — a fillet radius larger than the wall it's filleting, a face selector
that matches nothing. Chisel runs the code in a sandboxed subprocess, catches the
kernel's traceback, and hands it back to the model to fix. Three attempts before
it gives up. **The geometry kernel is the judge, not the model** — if it exports,
it's real.

Edits are conversational: the previous script is passed back as context, so
"make it 3mm thicker" re-derives the whole part rather than patching a mesh.

## Run it

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
.venv/bin/uvicorn app:app --reload
```

Open <http://localhost:8000>.

### Docker

```bash
docker build -t chisel .
docker run -p 8000:8000 -e ANTHROPIC_API_KEY=sk-ant-... chisel
```

The image warms the OpenCascade import at build time — without it the first
request pays a ~60s cold start while the kernel pages in.

## Layout

| File | What |
|---|---|
| `app.py` | FastAPI server: prompt → Claude → subprocess → STL, with the retry loop |
| `index.html` | Single-file UI — three.js viewport, no build step, no framework |
| `Dockerfile` | Deploys anywhere that takes a container |

## Limits (honest ones)

- **Complexity ceiling.** Brackets, enclosures, flanges, gears, knobs — reliable.
  Organic surfaces and full assemblies — not yet. Single solid bodies only.
- **No tolerance awareness.** It won't know your printer needs 0.2mm clearance on
  a press fit unless you say so.
- **Sandboxing is container-shaped.** Model-generated code runs in a subprocess
  with a timeout and a memory cap. That's appropriate for a throwaway container,
  not for a multi-tenant service — see the `ponytail:` note in `app.py`.

## License

MIT — see [LICENSE](LICENSE).
