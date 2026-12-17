from shapely import Polygon, plotting, minimum_bounding_circle, oriented_envelope, LinearRing, Point, LineString, MultiLineString
import matplotlib.pyplot as plt
from cfs3dp.cfs_generation import delete_small_polygons, generate_iso_contours, rotate, find_start_point, find_offset_point, deadzone_check, find_line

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
    #test iso-contour generation an easy and a hard polygon
    easy = Point(10, 10).buffer(10)  # Simple circle
    hard = Polygon([(-3, 0), (-3, 10), (3, 7), (7, 7), (13, 10), (13, 0), (7, 3), (3, 3),(-3, 0)])  # bowtie-like shape with long narrow segment
    assert len(generate_iso_contours(easy, 1, 99, False, 3)) == len(generate_iso_contours(easy, 1, 0, False, 3))  # there should be no bad points at all
    assert len(generate_iso_contours(hard, 0.45, 99, False, 3)) == 6  # no bad point filtering should be done
    assert len(generate_iso_contours(hard, 0.45, 40, False,3)) == 3  # the 4th and following contours have a narrow segment <0.45 and should be removed

def test_rotate():
    #test line rotation and geometry preservation with linestring and linearring
    ref_p = Point(4,4)
    ls = LineString(Point(10,10).buffer(6,quad_segs=16).exterior.coords[:-1])   #open linestring
    lr = Point(10,10).buffer(6,quad_segs=16).exterior   #closed linearring
    assert rotate(ls,ref_p).geom_type == "LineString"   #check type
    assert rotate(ls,ref_p).intersects(LineString([(14,10.3),(17,10.3)]))   #check if linestring got closed
    assert rotate(lr,ref_p).geom_type == "LinearRing"

def test_find_start_point():
    #test find_start_point with linestrings and linearrings in both direction. always should yield same point list.
    line = LineString([(0,0),(5,0),(5,4),(2,4),(0,0)])
    res = [[Point(5,0), 5.0, True], [Point(0,0), 5.0, False], [Point(0,0), 4.47213595499958, True], [Point(2,4), 4.47213595499958, False], [Point(5, 4), 4.0, True], [Point(5, 0), 4.0, False], [Point(2, 4), 3.0, True], [Point(5, 4), 3.0, False]]
    for i in range(len(res)):
        assert find_start_point(line,i) == res[i] and find_start_point(line.reverse(),i) == res[i] and find_start_point(LinearRing(line),i) == res[i] and find_start_point(LinearRing(line).reverse(),i) == res[i]

def test_find_offset_point():
    #test find_offset_point in both directions and with reference points
    line = Point(10,10).buffer(6).exterior
    origin_point = Point(16,10)
    ref1 = line.interpolate(2)
    ref2 = line.interpolate(-2)
    r1 = Point(15.911,9.009)
    r2 = Point(15.911,10.991)
    assert find_offset_point(line,origin_point,1,True,None,3).equals_exact(r1,0.001)
    assert find_offset_point(line, origin_point, 1, False, None, 3).equals_exact(r2, 0.001)
    assert find_offset_point(line, origin_point, 1, True, ref1, 3).equals_exact(r1, 0.001)
    assert find_offset_point(line, origin_point, 1, True, ref2, 3).equals_exact(r2, 0.001)

def test_deadzone_check():
    #test deadzone_check with various lines
    p = Point(10, 10).buffer(10)
    p = p.difference(Point(10, 10).buffer(5))
    l1 = LineString([(5, 10), (15, 10)])    #right through the middle of the deadzone
    l2 = LineString([(5, 5), (15, 5)])  #tangentially touching the deadzone
    l3 = LineString([(0, 10), (5, 10)]) #endpoint overlapping with deadzone
    l4 = LineString([(5, 4), (15, 4)])  #just below deadzone
    l5 = LineString([(0, 10), (4.9, 10)]) #endpoint just before deadzone
    assert not deadzone_check(l1,p,False) and not deadzone_check(l2,p,False) and not deadzone_check(l3,p,False) and deadzone_check(l4,p,False) and deadzone_check(l5,p,False)

def test_find_line():
    #test find_line with three concentric circles
    p = Point(5,5)
    lines = MultiLineString([LineString(p.buffer(5).exterior),LineString(p.buffer(4).exterior),LineString(p.buffer(3).exterior)])   #3 concentric circles
    merge_lines = MultiLineString([LineString([(0,0),(5,0)]),LineString([(5,0),(10,0)]),LineString([(0,5),(10,5)])])    #two lines that share the (5,0) and another unassociated line
    assert find_line(lines,Point(5,1)) == lines.geoms[1]
    assert find_line(merge_lines,Point(5,5)) == LineString([(0,5),(10,5)])  #the two intersecting lines should be merged into one


if __name__ == "__main__":
    test_delete_small_polygons()
    test_rotate()
    test_find_start_point()
    test_find_line()
    test_find_offset_point()
    test_deadzone_check()
    test_generate_iso_contours()