"""Export small vector symbols from the approved framework figure, not its labels."""

import json
from pathlib import Path
from xml.etree import ElementTree as ET

SITE = Path(__file__).resolve().parents[1]
SOURCE = SITE.parent / "docs/assets/rebuttalflow-architecture.excalidraw"
OUTPUT = SITE / "src/assets/workflow-symbols.svg"
# Contiguous strokes of each illustration in the canonical editable drawing.
SYMBOLS = {
    "review": (280, 295),
    "triage": (296, 312),
    "confirm": (344, 347),
    "clarify": (359, 369),
    "edit": (377, 383),
    "test": (391, 398),
    "protocol": (500, 515),
    "evidence": (544, 549),
    "critic": (431, 436),
    "audit": (417, 426),
    "publisher": (477, 484),
    "controller": (620, 629),
    "agent": (264, 273),
    "ledger": (636, 643),
}


def export():
    source = {
        e["id"]: e
        for e in json.loads(SOURCE.read_text())["elements"]
        if not e["isDeleted"]
    }
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg")
    for name, (start, end) in SYMBOLS.items():
        group = ET.SubElement(svg, "symbol", id=name)
        bounds = []
        for i in range(start, end + 1):
            e = source[f"rf-{i}"]
            x, y, w, h = (e[k] for k in ("x", "y", "width", "height"))
            if e["type"] == "line":
                points = [(x + px, y + py) for px, py in e["points"]]
                shape = ET.SubElement(
                    group,
                    "polyline",
                    points=" ".join(f"{a:.2f},{b:.2f}" for a, b in points),
                )
                bounds.extend(points)
            elif e["type"] == "rectangle":
                shape = ET.SubElement(
                    group,
                    "rect",
                    x=f"{x:.2f}",
                    y=f"{y:.2f}",
                    width=f"{w:.2f}",
                    height=f"{h:.2f}",
                    rx=str((e["roundness"] or {}).get("value", 0)),
                )
                bounds.extend([(x, y), (x + w, y + h)])
            elif e["type"] == "ellipse":
                shape = ET.SubElement(
                    group,
                    "ellipse",
                    cx=f"{x + w / 2:.2f}",
                    cy=f"{y + h / 2:.2f}",
                    rx=f"{w / 2:.2f}",
                    ry=f"{h / 2:.2f}",
                )
                bounds.extend([(x, y), (x + w, y + h)])
            else:
                raise ValueError(f"Unexpected {e['type']} in {name}")
            shape.attrib.update(
                {
                    "stroke": e["strokeColor"],
                    "stroke-width": str(e["strokeWidth"]),
                    "fill": "none"
                    if e["backgroundColor"] == "transparent"
                    else e["backgroundColor"],
                }
            )
        xs, ys = zip(*bounds)
        group.set(
            "viewBox",
            f"{min(xs) - 1.5:.2f} {min(ys) - 1.5:.2f} {max(xs) - min(xs) + 3:.2f} {max(ys) - min(ys) + 3:.2f}",
        )
        group.set("stroke-linejoin", "round")
        group.set("stroke-linecap", "round")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(svg)
    ET.ElementTree(svg).write(OUTPUT, encoding="utf-8")


if __name__ == "__main__":
    export()
