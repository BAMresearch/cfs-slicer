import numpy as np
import shapely
import trimesh
from shapely import unary_union


def convert(
    mesh: trimesh.Trimesh, layer_height_mm: float, preview: bool = False, vertical_shaft=None
) -> list[shapely.Polygon]:
    """
    Slices a given mesh with a specified layer height. Returns a list of shapely polygons.
    """

    # z bounds
    z_min, z_max = mesh.bounds[:, 2]

    # Heights relative to the first slicing plane. slices are done on the layer midpoint.
    heights = np.arange(layer_height_mm/2,z_max - z_min,layer_height_mm)

    # All sections are returned as Path2D
    sections = mesh.section_multiplane(
        plane_origin=mesh.bounds[0],
        plane_normal=[0, 0, 1],
        heights=heights,
    )

    if preview:
        scene = trimesh.Scene()
        for index, path in enumerate(sections):
            if path is None:
                continue
            path3d = path.to_3D()
            color = np.array([255, 165, 0, 255], dtype=np.uint8)
            path3d.colors = np.tile(color, (len(path3d.entities), 1))
            scene.add_geometry(path3d)
        mesh.visual.face_colors = [0, 0, 0, 110]
        scene.add_geometry(mesh)
        if vertical_shaft is not None:
            vertices = np.array(
                [
                    [vertical_shaft[0], vertical_shaft[1], mesh.bounds[0][2] - 10],
                    [vertical_shaft[0], vertical_shaft[1], mesh.bounds[1][2] + 10],
                ]
            )
            shaft = trimesh.path.Path3D(
                entities=[trimesh.path.entities.Line([0, 1])],
                vertices=vertices,
            )
            color = np.array([255, 0, 0, 255], dtype=np.uint8)
            shaft.colors = np.tile(color, (len(shaft.entities), 1))
            scene.add_geometry(shaft)
        scene.show()

    # sections are converted to polygons
    polygons = []
    for section in sections:
        if section is None:
            continue
        # convert to polygon
        polys = section.polygons_full
        # no polygons
        if not polys:
            raise ValueError("section could not be converted to polygons")
        # one polygon
        elif len(polys) == 1:
            polygons.append(polys[0])
        # multiple polygons e.g. holes
        else:
            polygons.append(unary_union(polys))
    return polygons
