"""Plotly figures: the T-s diagram and the sensitivity charts.

No Streamlit code here, so the figures can also be built in a notebook or a
test.  The only thermodynamics in this file is the sampling of curves
(saturation dome, isobars) so that they are drawn with their real shape.
"""

from typing import List, Optional, Tuple

import numpy as np
import plotly.graph_objects as go

from rankine import steam
from rankine.records import CycleResult, ProcessPath
from rankine.steam import State
from rankine.sweeps import SweepPoint

# Colours: one per kind of line, plus neutral greys for everything that is
# not data.  Line style (solid / dotted) repeats the distinction for readers
# who cannot tell the colours apart.
COLOUR_CYCLE = "#257de0"        # blue: the main cycle
COLOUR_EXTRACTION = "#f47230"   # orange: extraction steam condensing in heaters
COLOUR_DRAIN = "#00b894"        # aqua: heater drains through valves
COLOUR_DOME = "#8a8a8a"         # grey: saturation dome
COLOUR_REFERENCE = "#9c9c9c"

GROUP_STYLE = {
    "cycle": dict(name="Cycle (per kg of the stream shown)", color=COLOUR_CYCLE, dash="solid", width=2.5),
    "extraction": dict(name="Extraction steam cooling and condensing in a heater",
                       color=COLOUR_EXTRACTION, dash="dot", width=1.5),
    "drain": dict(name="Heater drain through a valve (constant enthalpy)",
                  color=COLOUR_DRAIN, dash="dot", width=1.5),
}


# ---------------------------------------------------------------------------
# Curves
# ---------------------------------------------------------------------------

def saturation_dome(T_min_c: float, points: int = 120) -> Tuple[np.ndarray, np.ndarray]:
    """The saturation dome as one closed curve: liquid line up, vapour line down.

    Temperatures are packed more closely near the critical point, where the
    dome curves sharply.
    """
    T_top = steam.CRITICAL_TEMPERATURE_C - 0.02
    fraction = 1.0 - np.linspace(1.0, 0.0, points) ** 2        # 0 ... 1, dense near 1
    temperatures = T_min_c + (T_top - T_min_c) * fraction
    liquid = [steam.saturated_liquid(steam.saturation_pressure(T)) for T in temperatures]
    vapour = [steam.saturated_vapour(steam.saturation_pressure(T)) for T in temperatures]
    # Close the small gap at the top with the midpoint, which is (very nearly)
    # the critical point.
    s_critical = 0.5 * (liquid[-1].s + vapour[-1].s)
    s = [st.s for st in liquid] + [s_critical] + [st.s for st in reversed(vapour)]
    T = [st.T for st in liquid] + [steam.CRITICAL_TEMPERATURE_C] + [st.T for st in reversed(vapour)]
    return np.array(s), np.array(T)


def isobar_between(start: State, end: State, points: int = 60) -> Tuple[List[float], List[float]]:
    """Points along a constant-pressure process from `start` to `end`.

    Heat exchange at constant pressure changes enthalpy steadily, so enthalpy
    is used as the running variable: every intermediate state is fixed by
    (p, h).  Below the critical pressure the path has two corners, where
    boiling starts and ends; those are added exactly so the flat boiling line
    is drawn sharp.  Above the critical pressure there are no corners: the
    line passes smoothly over the dome.
    """
    p = start.p
    enthalpies = list(np.linspace(start.h, end.h, points))
    if p < steam.CRITICAL_PRESSURE_BAR:
        low, high = min(start.h, end.h), max(start.h, end.h)
        for saturated in (steam.saturated_liquid(p), steam.saturated_vapour(p)):
            if low < saturated.h < high:
                enthalpies.append(saturated.h)
    enthalpies.sort(reverse=start.h > end.h)
    states = [steam.state_ph(p, h) for h in enthalpies]
    return [st.s for st in states], [st.T for st in states]


def path_points(path: ProcessPath) -> Tuple[List[float], List[float]]:
    if path.kind == "isobar":
        return isobar_between(path.start, path.end)
    # Pump, turbine segment or valve: only the end states are known.
    return [path.start.s, path.end.s], [path.start.T, path.end.T]


# ---------------------------------------------------------------------------
# T-s diagram
# ---------------------------------------------------------------------------

def ts_diagram(result: CycleResult) -> go.Figure:
    """Temperature-entropy diagram of the solved cycle."""
    fig = go.Figure()

    T_floor = max(1.0, result.min_temp_c - 25.0)
    dome_s, dome_T = saturation_dome(T_floor)
    fig.add_trace(go.Scatter(
        x=dome_s, y=dome_T, mode="lines", name="Saturation dome",
        line=dict(color=COLOUR_DOME, width=1.5), hoverinfo="skip",
    ))

    # One legend entry per group; every path is its own trace so that hovering
    # names the process.
    already_in_legend = set()
    for path in result.paths:
        style = GROUP_STYLE[path.group]
        s, T = path_points(path)
        fig.add_trace(go.Scatter(
            x=s, y=T, mode="lines", name=style["name"], legendgroup=path.group,
            showlegend=path.group not in already_in_legend,
            line=dict(color=style["color"], dash=style["dash"], width=style["width"]),
            hovertemplate=f"{path.name}<br>{path.start.p:.3g} bar"
                          + ("" if path.kind == "isobar" else f" to {path.end.p:.3g} bar")
                          + "<br>s = %{x:.3f} kJ/kg·K, T = %{y:.1f} °C<extra></extra>",
        ))
        already_in_legend.add(path.group)

    fig.add_trace(_state_markers(result))

    fig.update_layout(
        xaxis_title="Specific entropy s (kJ/kg·K)",
        yaxis_title="Temperature T (°C)",
        height=620,
        margin=dict(l=60, r=20, t=30, b=50),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        hovermode="closest",
    )
    fig.update_xaxes(range=[0, 9.5], showgrid=True)
    fig.update_yaxes(range=[0, max(result.max_temp_c, steam.CRITICAL_TEMPERATURE_C) + 40],
                     showgrid=True)
    return fig


def _state_markers(result: CycleResult) -> go.Scatter:
    """Numbered dots for the state points, with all properties on hover."""
    hover, positions = [], []
    for point in result.state_points:
        st = point.state
        dryness = "–" if st.x is None else f"{st.x:.4f}"
        hover.append(
            f"<b>{point.number}. {point.description}</b><br>"
            f"p = {st.p:.4g} bar<br>T = {st.T:.2f} °C<br>h = {st.h:.1f} kJ/kg<br>"
            f"s = {st.s:.4f} kJ/kg·K<br>x = {dryness}<br>{st.phase}"
        )
        positions.append(_label_position(point.description, point.number))
    return go.Scatter(
        x=[p.state.s for p in result.state_points],
        y=[p.state.T for p in result.state_points],
        mode="markers+text", name="State points",
        text=[str(p.number) for p in result.state_points],
        textposition=positions, textfont=dict(size=11),
        marker=dict(size=8, color=COLOUR_CYCLE, line=dict(color="white", width=1.5)),
        hovertext=hover, hovertemplate="%{hovertext}<extra></extra>",
    )


def _label_position(description: str, number: int) -> str:
    """Put water-side labels to the left of the liquid line and steam-side labels to the right.

    Pump inlet and outlet almost coincide on this diagram, so neighbouring
    water-side labels alternate between above and below.
    """
    steam_side = description.startswith(("Main steam", "Extraction", "Cold reheat",
                                         "Hot reheat", "Turbine exhaust"))
    if steam_side:
        return "middle right"
    if "drain" in description:
        return "bottom right"
    return "top left" if number % 2 == 0 else "bottom left"


# ---------------------------------------------------------------------------
# Sensitivity charts
# ---------------------------------------------------------------------------

def sensitivity_chart(points: List[SweepPoint], x_title: str, current_value: Optional[float],
                      mark_maximum: bool = False, whole_numbers: bool = False) -> go.Figure:
    """Cycle efficiency against one input, with the current operating point marked."""
    x = [p.value for p in points]
    y = [100.0 * p.efficiency for p in points]
    dryness = ["superheated" if p.exhaust_dryness is None else f"{p.exhaust_dryness:.3f}"
               for p in points]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="lines+markers" if whole_numbers else "lines", name="Cycle efficiency",
        line=dict(color=COLOUR_CYCLE, width=2), marker=dict(size=8),
        customdata=dryness,
        hovertemplate="%{x:.4g}<br>efficiency %{y:.2f} %<br>exhaust dryness %{customdata}"
                      "<extra></extra>",
    ))

    if mark_maximum and points:
        best = max(points, key=lambda p: p.efficiency)
        fig.add_trace(go.Scatter(
            x=[best.value], y=[100.0 * best.efficiency], mode="markers+text",
            name="Optimum", text=[f"optimum ≈ {best.value:.0f} bar"], textposition="bottom center",
            marker=dict(size=11, symbol="diamond", color=COLOUR_EXTRACTION,
                        line=dict(color="white", width=1.5)),
            hovertemplate="optimum: %{x:.1f} bar, %{y:.2f} %<extra></extra>",
        ))

    if current_value is not None and x and min(x) <= current_value <= max(x):
        fig.add_vline(x=current_value, line=dict(color=COLOUR_REFERENCE, width=1, dash="dash"),
                      annotation_text="current", annotation_position="top")

    fig.update_layout(
        xaxis_title=x_title, yaxis_title="Cycle efficiency (%)",
        height=340, margin=dict(l=60, r=20, t=30, b=50), showlegend=False,
    )
    if whole_numbers:
        fig.update_xaxes(dtick=1)
    return fig
