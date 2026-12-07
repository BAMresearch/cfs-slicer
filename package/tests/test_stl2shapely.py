from cfs3dp.stl2shapely import convert
import trimesh
from shapely import Polygon, equals_exact

def test_convert():
    # test stl conversion with a simple 5mm cube stl
    m = trimesh.creation.box(extents=[5, 5, 5]) #5mm cube
    res = [
        Polygon([(0.0, 0.0), (4.5, 0.0), (5.0, 0.0), (5.0, 4.5), (5.0, 5.0), (0.5, 5.0), (0.0, 5.0), (0.0, 0.5), (0.0, 0.0)]),
        Polygon([(0.0, 0.0), (3.5, 0.0), (5.0, 0.0), (5.0, 3.5), (5.0, 5.0), (1.5, 5.0), (0.0, 5.0), (0.0, 1.5), (0.0, 0.0)]),
        Polygon([(0.0, 0.0), (2.5, 0.0), (5.0, 0.0), (5.0, 2.5), (5.0, 5.0), (2.5, 5.0), (0.0, 5.0), (0.0, 2.5), (0.0, 0.0)]),
        Polygon([(0.0, 0.0), (1.5, 0.0), (5.0, 0.0), (5.0, 1.5), (5.0, 5.0), (3.5, 5.0), (0.0, 5.0), (0.0, 3.5), (0.0, 0.0)]),
        Polygon([(0.0, 0.0), (0.5, 0.0), (5.0, 0.0), (5.0, 0.5), (5.0, 5.0), (4.5, 5.0), (0.0, 5.0), (0.0, 4.5), (0.0, 0.0)])
    ]
    assert equals_exact(res,convert(m,1,False,None),0.001).all()

if __name__ == "__main__":
    test_convert()