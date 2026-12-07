from shapely import Polygon, plotting, minimum_bounding_circle, oriented_envelope, LinearRing
import matplotlib.pyplot as plt
from cfs3dp.cfs_generation import delete_small_polygons, generate_iso_contours

def test_delete_small_polygons():
    #test delete_small_polygons' various criteria
    p1 = Polygon([])    #empty Polygon
    p2 = Polygon([(1,1),(1,4),(1,1)])   #Polygon with no area
    p3 = Polygon([(1,1),(2,0),(3,1),(2,2),(1,1)])   #Polygon with bounding radius smaller than line width
    p4 = Polygon([(1,1), (2, 0), (3, 1), (2, 5), (1, 1)])  #Polygon with bounding radius exactly the size of line width but too small oriented envelope
    p5 = Polygon([(1, 1), (2, 2), (3, 2), (4, 2), (6, 1), (6, 7),(4,6),(3,6),(2,6),(1,7),(1, 1)]) #Polygon with too many bad points
    p6 = Polygon([(1, 1), (3, 2), (4, 2), (6, 1), (6, 7),(4,6),(3,6),(1,7),(1, 1)]) #Polygon with few enough bad points to pass
    distance = 5
    bad_points_ratio = 50
    small_polygons = []
    assert delete_small_polygons(p1,distance,small_polygons,bad_points_ratio,False,3)
    assert delete_small_polygons(p2,distance,small_polygons,bad_points_ratio,False,3)
    assert delete_small_polygons(p3,distance,small_polygons,bad_points_ratio,False,3)
    assert delete_small_polygons(p4,distance,small_polygons,bad_points_ratio,False,3)
    assert delete_small_polygons(p5,distance,small_polygons,bad_points_ratio,False,3)
    assert not delete_small_polygons(p6,distance,small_polygons,bad_points_ratio,False,3)

def test_generate_iso_contours():
    #test iso-contour generation with a simple rectangle
    p = Polygon([(0,0),(5,0),(5,5),(0,5),(0,0)])
    res = [LinearRing([(1.0, 4.0), (4.0, 4.0), (4.0, 1.0), (1.0, 1.0), (1.0, 4.0)]),LinearRing([(3.0, 3.0), (3.0, 2.0), (2.0, 2.0), (2.0, 3.0), (3.0, 3.0)])]
    assert generate_iso_contours(p,1,99,False,3)[0] == res


if __name__ == "__main__":
    test_delete_small_polygons()
    test_generate_iso_contours()