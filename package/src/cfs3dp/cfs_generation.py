from shapely import LineString, LinearRing, MultiPoint, MultiLineString, Polygon, Point, minimum_bounding_radius, oriented_envelope


def delete_small_polygons(p: Polygon, distance: float, small_polygons:list[Polygon | None], bad_points_ratio: float, verbose: bool, buffer_precision:int) -> bool:
    """
    Deletes polygon if deletion criteria are met:
        - Empty: delete if empty
        - Area: delete if area is 0
        - Bounding radius: delete if minimum bounding radius is smaller than distance/2, meaning the polygon is smaller than the line distance
        - Oriented envelope: delete if width or height of oriented enveloping rectangle is smaller than the line distance
        - Bad points: A point is considered bad if not spaced at least distance apart from other geometry
    :param p: Polygon
    :param distance: Line Distance
    :param small_polygons: List of deleted small polygons to be appended
    :param bad_points_ratio: Maximum bad points ratio in %
    :param verbose: Enable verbose processing
    :param buffer_precision: Quad_segs precision. Adjusts exponent. Default: 2**3
    :return: True if at least one deletion criteria is met, False otherwise.
    """

    #empty check
    if p.is_empty:
        if verbose: print("[cfs_generation.delete_small_polygons]: Failed on emtpy check.")
        return True
    delete = False
    # area check
    if p.area == 0:
        if verbose: print("[cfs_generation.delete_small_polygons]: Failed on area check.")
        delete = True
    else:
        # bounding radius checking
        if minimum_bounding_radius(p) < distance / 2:
            if verbose: print("[cfs_generation.delete_small_polygons]: Failed on bounding radius: ", minimum_bounding_radius(p)," smaller than line width of",distance/2,".")
            delete = True
        else:
            # oriented envelope checking
            e = p.oriented_envelope
            height = Point(e.exterior.coords[1]).distance(Point(e.exterior.coords[2]))
            width = Point(e.exterior.coords[0]).distance(Point(e.exterior.coords[1]))
            if width<distance or height<distance:
                if verbose: print("[cfs_generation.delete_small_polygons]: Failed on bounding box: Box with height",height, "and width",width,"smaller than line width of", distance, ".")
                delete = True
            else:
                # bad points checking
                bad_points = 0
                for point in p.exterior.coords:
                    # count bad points of polygon. a point is considered bad, if its distance circle has more than two intersection points. since oriented envelope checking came before this, edge-cases for small polygons cant happen here.
                    if (
                        type(Point(point).buffer(distance,quad_segs=2**buffer_precision).exterior.intersection(p.exterior)) is MultiPoint
                        and len(Point(point).buffer(distance,quad_segs=2**buffer_precision).exterior.intersection(p.exterior).geoms) > 2
                    ):
                        bad_points += 1
                # delete polygon if more than bad_points_ratio of its points are bad
                if (bad_points / len(p.exterior.coords) * 100) > bad_points_ratio:
                    if verbose: print("[cfs_generation.delete_small_polygons]: Failed on bad points check.")
                    delete = True
    if delete:
        if verbose: print("[cfs_generation.delete_small_polygons]: removed small polygon with ", len(p.exterior.coords), " points.")
        # add polygon to list before deletion
        small_polygons.append(p)
        return True
    return False

def generate_iso_contours(polygon:Polygon, distance:float, bad_points_ratio:float, verbose:bool, buffer_precision:int) -> tuple[list[LinearRing | list[LinearRing]] | list, list[Polygon]] | list :
    """
    Generates iso-contours from input-polygon using buffer-clipping.
    :param polygon: Polygon
    :param distance: Line Distance
    :param bad_points_ratio: See cfs_generation.delete_small_polygons
    :param verbose: Enable verbose processing
    :param buffer_precision: Quad_segs precision. Adjust exponent. Default: 2**3
    :return: List of polygon iso-contours and discarded polygons. iso-contour-list may contain multiple lists from processed multipolygons.
    """

    small_polygons = []
    # recursion anchor
    if polygon.is_empty:
        return []
    # clip polygon exterior and check deletion criteria before further processing
    clipped = polygon.exterior.buffer(distance,cap_style='flat',join_style='mitre',quad_segs=2**buffer_precision)
    if delete_small_polygons(clipped, distance, small_polygons, bad_points_ratio, verbose, buffer_precision):
        if verbose: print("[cfs_generation.delete_small_polygons]: Polygon too small to process after outer crop.")
        # discard polygon if too small
        return []
    # clip polygon interior if clipped exterior would intersect it
    for interior in polygon.interiors:
        for clipped_interior in clipped.interiors:
            if clipped_interior.intersects(interior):
                if verbose: print("[cfs_generation.delete_small_polygons]: Exterior intersects after clip. Clipping interior.")
                polygon = polygon.difference(interior.buffer(distance / 2, cap_style='flat', join_style='mitre'))
    #clip polygon with buffer
    polygon:Polygon = polygon.difference(clipped)
    #add resulting isocontours to list
    iso_contours = []
    if polygon.geom_type == 'Polygon':
        #check polygon before further processing
        if delete_small_polygons(polygon, distance, small_polygons, bad_points_ratio, verbose, buffer_precision):
            return []
        #add current contour
        iso_contours.append(polygon.exterior)
        #recursion call
        res = generate_iso_contours(polygon, distance, bad_points_ratio, verbose, buffer_precision)
        if res:
            #add to lists
            iso_contours.extend(res[0])
            small_polygons.extend(res[1])
    elif polygon.geom_type == 'MultiPolygon':
        if verbose: print("[cfs_generation.delete_small_polygons]: Clip result is MultiPolygon.")
        #Multipolygons result from concave polygons.
        for p in polygon.geoms:
            #append separate list for each valid polygon
            if not delete_small_polygons(p, distance, small_polygons, bad_points_ratio, verbose, buffer_precision):
                #add current contour
                iso_contours.append([p.exterior])
                #recursion call
                res = generate_iso_contours(p, distance, bad_points_ratio, verbose, buffer_precision)
                if res:
                    #add to lists
                    iso_contours[-1].extend(res[0])
                    small_polygons.extend(res[1])
    else:
        #other geom types cant be processed
        return []
    # return generated contours and discarded polygons
    return iso_contours, small_polygons