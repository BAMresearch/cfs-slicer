import matplotlib
import matplotlib.pyplot as plt
from shapely import LineString, plotting

def plot_path(
    path: list[tuple[float, float]], distance: float, color_scheme: int = 1, big_lines: bool = False
) -> None:
    """
    Plots given path (list format)
    :param path: path to plot
    :param distance: line distance (used for big_lines plotting)
    :param color_scheme: color scheme of plot. 1: orange/black, 0: blue/white
    :param big_lines: plot accurate line widths. Lines plotted with width=distance if true, else with width=distance*0.4
    """

    plt.clf()
    matplotlib.rcParams["savefig.pad_inches"] = 0
    matplotlib.rcParams["lines.solid_capstyle"] = "round"
    ax = plt.axes((0.0, 0.0, 1.0, 1.0), frameon=False)
    ax.set_aspect("equal", "box")
    ax.get_xaxis().set_visible(False)
    ax.get_yaxis().set_visible(False)
    plt.autoscale(tight=True)
    if len(path) > 0:
        ls = LineString(path)
        if big_lines:
            if color_scheme:
                plotting.plot_polygon(
                    ls.buffer((distance / 2) * 0.999999).difference(ls.buffer((distance / 2) * 0.8)),
                    facecolor="black",
                    edgecolor="black",
                    add_points=False,
                    linewidth=0,
                    zorder=2,
                )
                plotting.plot_polygon(
                    ls.buffer((distance / 2) * 0.8),
                    facecolor="orange",
                    edgecolor="orange",
                    add_points=False,
                    linewidth=0,
                    zorder=2,
                )
            else:
                plotting.plot_polygon(
                    ls.buffer((distance / 2) * 0.999999).difference(ls.buffer((distance / 2) * 0.8)),
                    facecolor="#1E90FFE0",
                    edgecolor="#1E90FFE0",
                    add_points=False,
                    linewidth=0,
                    zorder=2,
                )
                plotting.plot_polygon(
                    ls.buffer((distance / 2) * 0.8),
                    facecolor="#00BFFFE0",
                    edgecolor="#00BFFFE0",
                    add_points=False,
                    linewidth=0,
                    zorder=2,
                )
        else:
            plotting.plot_polygon(
                ls.buffer((distance / 2) * 0.4),
                facecolor="#1f77b4",
                edgecolor="#1f77b4",
                add_points=False,
                linewidth=0,
                zorder=2,
            )
    plt.gca().invert_yaxis()


def get_distinct_colors(n:int) -> list[tuple[float, float, float, float]]:
    """
    Returns a list of distinct rgba colors for n points.
    :param n: number of colors
    :return: list of colors
    """

    cmap = plt.get_cmap("hsv")
    return [cmap(i / n) for i in range(n)]