"""Chisel — text to CAD. Prompt in, STL out."""
import re
import resource
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import anthropic
from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

HERE = Path(__file__).parent
OUT = Path(tempfile.gettempdir()) / "chisel"
OUT.mkdir(exist_ok=True)

MODEL = "claude-opus-5"
TIMEOUT = 40
MAX_TRIES = 3

SYSTEM = """You write CADQuery 2.x scripts. Rules:

- Output ONE fenced python block. No prose outside it.
- `import cadquery as cq` at the top.
- Assign the final Workplane or Shape to a variable named `result`.
- Units are millimetres.
- No file I/O, no network, no `show_object`, no `input()`.
- Prefer parametric code: name your dimensions as variables at the top.
- Keep it buildable — a fillet radius larger than the wall will fail the kernel.

Example:

```python
import cadquery as cq

width, depth, height, hole_d = 40.0, 30.0, 12.0, 8.0
result = (
    cq.Workplane("XY")
    .box(width, depth, height)
    .faces(">Z").workplane().hole(hole_d)
    .edges("|Z").fillet(3.0)
)
```
"""

FOOTER = """
import cadquery as _chisel_cq
_chisel_cq.exporters.export(result, "out.stl")
"""

app = FastAPI()
client = anthropic.Anthropic()


class Req(BaseModel):
    prompt: str
    prev_code: str | None = None


def _limits():
    # ponytail: subprocess + timeout + 2GB cap. The container is the real sandbox;
    # swap for nsjail/gVisor if this ever runs untrusted input outside a throwaway container.
    try:
        resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
    except (ValueError, OSError):
        pass  # macOS ignores RLIMIT_AS; the cap applies on Linux, where this deploys


def run_cad(code: str) -> tuple[str | None, str | None]:
    """Execute CADQuery code in a temp dir. Returns (stl_id, error)."""
    work = OUT / uuid.uuid4().hex
    work.mkdir()
    (work / "m.py").write_text(code + FOOTER)
    try:
        p = subprocess.run(
            [sys.executable, "m.py"],
            cwd=work, capture_output=True, text=True,
            timeout=TIMEOUT, preexec_fn=_limits,
        )
    except subprocess.TimeoutExpired:
        return None, f"Timed out after {TIMEOUT}s — the model is too complex or the kernel hung."
    if p.returncode != 0:
        return None, p.stderr[-2000:]
    stl = work / "out.stl"
    if not stl.exists():
        return None, "Script ran but produced no geometry."
    return work.name, None


def ask(messages: list[dict]) -> str:
    r = client.messages.create(
        model=MODEL, max_tokens=8000, system=SYSTEM,
        output_config={"effort": "medium"}, messages=messages,
    )
    text = "".join(b.text for b in r.content if b.type == "text")
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()


@app.post("/gen")
def gen(req: Req):
    ask_text = req.prompt
    if req.prev_code:
        ask_text = f"Here is the current model:\n\n```python\n{req.prev_code}\n```\n\nChange it: {req.prompt}"
    messages = [{"role": "user", "content": ask_text}]

    for _ in range(MAX_TRIES):
        code = ask(messages)
        stl_id, err = run_cad(code)
        if stl_id:
            return {"code": code, "stl": f"/stl/{stl_id}"}
        # feed the traceback back and let it fix itself
        messages += [
            {"role": "assistant", "content": f"```python\n{code}\n```"},
            {"role": "user", "content": f"That failed:\n\n{err}\n\nFix it. Same rules."},
        ]
    return {"code": code, "error": err}


@app.get("/stl/{sid}")
def stl(sid: str):
    f = OUT / sid / "out.stl"          # uuid hex only — no traversal
    if not re.fullmatch(r"[0-9a-f]{32}", sid) or not f.exists():
        return HTMLResponse("not found", status_code=404)
    return FileResponse(f, media_type="model/stl", filename="model.stl")


@app.get("/")
def index():
    return HTMLResponse((HERE / "index.html").read_text())
