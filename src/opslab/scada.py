"""The operator's screen and alarms for a 3D line, generated from the company definition and loaded into FUXA."""

import os
from html import escape

import httpx

from opslab.opcua import DEFAULT_URL
from opslab.profile import Line

URL = "http://127.0.0.1:1881"
DEVICE = "line"
# The PLC's station states (factory/<line>/plc/program.st): word and colour on the screen.
STATES = {0: ("waiting", "#6e7681"), 1: ("working", "#2da44e"), 2: ("blocked", "#d4a72c"),
          3: ("fault", "#cf222e"), 4: ("jammed", "#e16f24")}  # fmt: skip
FAULT, JAMMED = 3, 4
BACKGROUND, CARD, TEXT, MUTED = "#111217", "#1c1f26", "#e6e6e6", "#8b949e"
WIDTH, COLUMN = 1240, 240


def tags(line: Line) -> dict[str, str]:
    """The PLC variables the screen reads and writes, with their OPC UA types."""
    result = {}
    for number in range(1, len(line.stations) + 1):
        result |= {f"Main.State{number}": "Int16", f"Main.S{number}.Cycles": "Int32", f"Main.Fault{number}": "Boolean"}
    return result | {"Main.Fed": "Int32", "Main.Good": "Int16", "Main.Rejected": "Int16", "Main.Halt": "Boolean"}


class _Screen:
    """A FUXA view is an SVG drawing, with a list saying which of its elements follow or set a variable."""

    def __init__(self):
        self.svg: list[str] = []
        self.items: dict[str, dict] = {}

    def text(self, x: int, y: int, words: str, size: int = 14, colour: str = TEXT) -> None:
        self.svg.append(f'<text x="{x}" y="{y}" fill="{colour}" stroke-width="0" font-size="{size}" '
                        f'font-family="sans-serif" text-anchor="middle">{escape(words)}</text>')  # fmt: skip

    def card(self, x: int, y: int, width: int, height: int) -> None:
        self.svg.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="8" fill="{CARD}" '
                        'stroke-width="0"/>')  # fmt: skip

    def _bind(self, key: str, kind: str, label: str, tag: str, name: str = "", **more) -> None:
        properties = {"variableId": tag, "events": [], "ranges": []} | more
        self.items[key] = {
            "id": key,
            "type": f"svg-ext-{kind}",
            "name": name or key,
            "label": label,
            "property": properties,
        }

    def value(self, x: int, y: int, tag: str, size: int = 22) -> None:
        key = f"VAL_{len(self.items)}"
        self.svg.append(f'<g id="{key}" type="svg-ext-value"><text id="{key}_t" x="{x}" y="{y}" fill="{TEXT}" '
                        f'stroke-width="0" font-size="{size}" font-family="sans-serif" text-anchor="middle">'
                        "-</text></g>")  # fmt: skip
        self._bind(key, "value", "Value", tag)

    def lamp(self, x: int, y: int, tag: str, colours: dict[int, str], radius: int = 26) -> None:
        key = f"GSE_{len(self.items)}"
        self.svg.append(f'<g id="{key}" type="svg-ext-gauge_semaphore"><ellipse id="{key}_e" cx="{x}" cy="{y}" '
                        f'rx="{radius}" ry="{radius}" fill="{BACKGROUND}" stroke="{MUTED}"/></g>')  # fmt: skip
        ranges = [{"type": "range", "min": str(v), "max": str(v), "color": c} for v, c in colours.items()]
        self._bind(key, "gauge_semaphore", "HtmlSemaphore", tag, ranges=ranges)

    def button(self, x: int, y: int, words: str, tag: str, write: int, colour: str) -> None:
        key = f"HXB_{len(self.items)}"
        box = f'x="{x}" y="{y}" width="96" height="30"'
        style = f"width:100%;height:100%;background:{colour};color:#fff;border:0;border-radius:4px;cursor:pointer"
        self.svg.append(f'<g id="{key}" type="svg-ext-html_button"><rect {box} fill="{colour}" stroke-width="0"/>'
                        f'<foreignObject {box} id="H-{key}"><button style="{style}" id="B-{key}">{escape(words)}'
                        "</button></foreignObject></g>")  # fmt: skip
        self._bind(key, "html_button", "HtmlButton", tag, name=words, events=[
            {"type": "click", "action": "onSetValue", "actparam": str(write)}])  # fmt: skip

    def view(self, identifier: str, name: str, height: int) -> dict:
        drawing = (f'<svg width="{WIDTH}" height="{height}" xmlns="http://www.w3.org/2000/svg" '
                   f'xmlns:html="http://www.w3.org/1999/xhtml"><g>{"".join(self.svg)}</g></svg>')  # fmt: skip
        profile = {"width": WIDTH, "height": height, "bkcolor": BACKGROUND}
        return {"id": identifier, "name": name, "type": "svg", "profile": profile, "variables": {},
                "items": self.items, "svgcontent": drawing}  # fmt: skip


def _view(line: Line) -> dict:
    screen = _Screen()
    screen.text(WIDTH // 2, 40, f"{line.id} {line.name}", 24)
    colours = {value: colour for value, (_, colour) in STATES.items()}
    for number, station in enumerate(line.stations, 1):
        left = 20 + (number - 1) * COLUMN
        middle = left + COLUMN // 2 - 10
        screen.card(left, 70, COLUMN - 20, 270)
        screen.text(middle, 100, station.id, 13, MUTED)
        screen.text(middle, 122, station.name, 15)
        screen.lamp(middle, 170, f"Main.State{number}", colours)
        screen.value(middle, 240, f"Main.S{number}.Cycles")
        screen.text(middle, 260, "units done", 12, MUTED)
        screen.button(left + 8, 290, "Stop", f"Main.Fault{number}", 1, "#a40e26")
        screen.button(left + 116, 290, "Release", f"Main.Fault{number}", 0, "#30363d")
    for index, (_, (word, colour)) in enumerate(STATES.items()):
        x = 420 + index * 110
        screen.svg.append(f'<ellipse cx="{x}" cy="365" rx="7" ry="7" fill="{colour}" stroke-width="0"/>')
        screen.text(x + 45, 370, word, 13, MUTED)
    for index, (words, tag) in enumerate((("fed", "Main.Fed"), ("good", "Main.Good"), ("rejected", "Main.Rejected"))):
        left = 20 + index * COLUMN
        screen.card(left, 395, COLUMN - 20, 100)
        screen.value(left + 110, 450, tag, 32)
        screen.text(left + 110, 478, f"units {words}", 12, MUTED)
    screen.card(740, 395, 480, 100)
    screen.text(860, 425, "feeding of new units", 12, MUTED)
    screen.lamp(980, 421, "Main.Halt", {0: "#2da44e", 1: "#cf222e"}, 9)
    screen.button(750, 450, "Stop feeding", "Main.Halt", 1, "#a40e26")
    screen.button(866, 450, "Feed", "Main.Halt", 0, "#30363d")
    return screen.view("v_line", f"{line.id} line", 520)


def _alarm(number: int, station, state: int, words: str) -> dict:
    """Raised while the station is in the state; stays listed until the state has passed and someone acknowledged it."""
    colour = STATES[state][1]
    active = {"enabled": True, "checkdelay": 1, "min": state, "max": state, "timedelay": 0,
              "text": f"{station.id} {station.name}: {words}", "group": station.id, "ackmode": "ackactive",
              "bkcolor": colour, "color": "#ffffff"}  # fmt: skip
    off = {"enabled": False}
    return {"name": f"{station.id} {words}", "property": {"variableId": f"Main.State{number}"},
            "highhigh": active if state == FAULT else off, "high": active if state == JAMMED else off,
            "low": off, "info": off, "actions": []}  # fmt: skip


def project(line: Line, endpoint: str = DEFAULT_URL) -> dict:
    device = {"id": DEVICE, "name": f"{line.id} PLC", "type": "OPCUA", "enabled": True, "polling": 500,
              "property": {"address": endpoint},
              "tags": {name: {"id": name, "name": name, "type": kind, "address": f"ns=1;s={name}"}
                       for name, kind in tags(line).items()}}  # fmt: skip
    alarms = [_alarm(number, station, state, words) for number, station in enumerate(line.stations, 1)
              for state, words in ((FAULT, "fault"), (JAMMED, "jammed"))]  # fmt: skip
    header = {"alarms": "fix", "infos": "hide", "bkcolor": CARD, "fgcolor": TEXT}
    view = _view(line)
    layout = {"start": view["id"], "navigation": {"mode": "void", "type": "block", "items": []}, "header": header,
              "theme": "dark", "zoom": "autoresize"}  # fmt: skip
    server = {"id": "0", "name": "FUXA Server", "type": "FuxaServer", "property": {}}
    return {"version": "1.00", "server": server, "devices": {DEVICE: device},
            "hmi": {"views": [view], "layout": layout}, "alarms": alarms}  # fmt: skip


def load(line: Line) -> str:
    """Replace whatever FUXA holds with the line's screen. Edits made in FUXA's editor are lost."""
    url = os.environ.get("SCADA_URL", URL)
    response = httpx.post(f"{url}/api/project", json=project(line), timeout=30)
    response.raise_for_status()
    return url
