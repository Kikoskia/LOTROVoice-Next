"""Select the capture display by the location of the foreground window."""


def choose_monitor(monitors, rect):
    """monitors excludes the virtual-desktop entry; select greatest overlap."""
    left, top, right, bottom = rect
    if not monitors:
        raise ValueError("No physical monitors")
    def overlap(m):
        width = max(0, min(right, m["left"] + m["width"]) - max(left, m["left"]))
        height = max(0, min(bottom, m["top"] + m["height"]) - max(top, m["top"]))
        return width * height
    return max(monitors, key=overlap)
