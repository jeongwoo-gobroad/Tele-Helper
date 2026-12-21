"""The AI picks a marker on the shared phone grid. Remote touch marks are separate."""


# 카메라 영상은 OpenCV의 BGR 순서예요.
COLORS = {
    "red": (43, 37, 234),
    "orange": (0, 135, 255),
    "cyan": (250, 220, 0),
    "blue": (245, 86, 15),
    "green": (97, 192, 0),
    "magenta": (188, 15, 231),
}
OPACITIES = (30, 45, 60, 75)
VERTICES = {"tl": (0, 0), "tr": (1, 0), "bl": (0, 1), "br": (1, 1)}


def marker_schema(cells):
    def options(values):
        return {"type": "string", "enum": list(values)}

    return {
        "mode": options(("cell", "point", "none")),
        "cell": options(["", *cells]),
        "vertex": options(["", *VERTICES]),
        "color": options(COLORS),
        "opacity": {"type": "integer", "enum": list(OPACITIES)},
    }


def valid_marker(result, cells):
    mode, cell, vertex = result["mode"], result["cell"], result["vertex"]
    if (result["color"] not in COLORS or type(result["opacity"]) is not int
            or result["opacity"] not in OPACITIES):
        return False
    if mode == "none":
        return cell == vertex == ""
    return cell in cells and (
        (mode == "point" and vertex in VERTICES) or (mode == "cell" and vertex == "")
    )
