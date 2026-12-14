from shapely import LineString, LinearRing, MultiPoint, MultiLineString, Polygon, Point, minimum_bounding_radius, oriented_envelope, split, plotting, orient_polygons, remove_repeated_points
import matplotlib.pyplot as plt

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

def rotate(line: LineString | LinearRing, p:Point) -> LineString | LinearRing:
    """
    Rotates a LineString or LinearRing so its first point is closes to the reference point. A possible intended opening between LineString start and end gets closed when rotated, a new point may also be inserted for both LineStrings and LinearRings.
    :param line: Line to be rotated
    :param p: Reference point
    :return: Rotated line
    """
    #ensure clockwise orientation
    if LinearRing(line).is_ccw:
        line = line.reverse()
    #preserve geometry type
    is_ring = True if line.geom_type == "LinearRing" else False
    #split linestring at closest point on line to reference point
    closest_point = line.interpolate(line.project(p))
    seg1, seg2 = [list(elem.coords) for elem in split(LineString(line),closest_point).geoms]
    #reassemble new line
    new_line = LinearRing(seg2+seg1) if is_ring else LineString(seg2+seg1)
    #remove any duplicate points
    return remove_repeated_points(new_line)

def find_start_point(line: LineString | LinearRing, candidate_index) -> list[Point, float,bool]:
    """
    Finds nth-best connection start-point. Candidates are ranked by the length of their adjacent lines. Each point has two adjacent lines and as such is ranked two times. Line_direction specifies, which line to use.
    :param line: Line-geometry to be evalulated
    :param candidate_index: Which point to pick
    :return: [Point, adjacent_line_length, line_direction]
    """
    # Ensure clockwise orientation
    if LinearRing(line).is_ccw:
        line = line.reverse()
    # Create list of [point,length,direction:forwards?], so that each point is listed 2 times with its forward and backward adjacent line length.
    # LinearRing conversion ensures no valid points get discarded.
    points = [Point(p) for p in LinearRing(line).coords[:-1]]
    candidates = []
    for index, point in enumerate(points):
        length = points[index-1].distance(point)
        candidates.append([points[index-1], length, True])
        candidates.append([point, length, False])
    #sort by longest line descending
    candidates.sort(key=lambda x: x[1],reverse=True)
    #pick candidate at index
    return candidates[candidate_index]

def find_offset_point(line: LineString | LinearRing, origin_point:Point, distance:float, direction:bool, reference_point:Point | None, buffer_precision:int) -> Point:
    """
    Finds point on line offset by distance from origin point. Offset direction is either picked manually or infered from given reference point.
    :param line: Line to be searched
    :param origin_point: Origin point for offset
    :param distance: Offset distance
    :param direction: Offset direction. Forward if True, else False
    :param reference_point: Point in desired direction from origin point
    :param buffer_precision: Quad_segs precision. Adjust exponent. Default: 2**3
    :return:
    """
    #ensure clockwise orientation, convert to linearring to prevent multilinestring formation when intersecting around linestring start/end
    line = LinearRing(line)
    if line.is_ccw:
        line = line.reverse()
    #find correct line for offset point
    line_candidates = line.intersection(origin_point.buffer(distance,quad_segs=2**buffer_precision))
    chosen_line = None
    if line_candidates.geom_type == "MultiLineString":
        for cand in line_candidates.geoms:
            if cand.inersects(origin_point):
                #correct line found
                chosen_line = cand
    else:
        chosen_line = line_candidates
    if not chosen_line:
        raise RuntimeError("[cfs_generation.find_offset_point]: No valid candidate line found for line:\n",list(line.coords),"\nwith origin point ",origin_point,", direction ",direction," and reference point ",reference_point)
    candidate_points = chosen_line.coords
    offset_point = None
    # pick correct candidate point.
    if reference_point:
        #if given a reference point, the point closer to the reference point is picked.
        offset_point = Point(candidate_points[0]) if Point(candidate_points[0]).distance(reference_point) < Point(candidate_points[-1]).distance(reference_point) else Point(candidate_points[-1])
    else:
        #pick point by direction. since clockwise orientation is ensured, the point further along the line is the latter.
        offset_point = Point(candidate_points[-1]) if direction else Point(candidate_points[0])
    if not offset_point:
        raise RuntimeError("[cfs_generation.find_offset_point]: No valid offset point found from candidates ",candidate_points," for line:\n",list(line.coords),"\nwith origin point ",origin_point,", direction ",direction," and reference point ",reference_point)
    return offset_point

def deadzone_check(line: LineString | LinearRing, polygon:Polygon, verbose:bool) -> bool:
    """
    Checks if line intersects any polygon interior.
    :param line: Line to be checked
    :param polygon: Polygon to be checked against
    :param verbose: Enable verbose processing
    :return: True if check passed, False otherwise.
    """
    deadzones = polygon.interiors
    for elem in deadzones:
        if elem.intersects(line):
            if verbose: print("[cfs_generation.deadzone_check]: Contour intersects deadzone!]")
            return False
    return True


#TODO: this doenst to the initial distance/2 clip we need for 3d printed layers! we need to do this in whatever function calls it.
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
    # orient all polygon exteriors to be clockwise and all interiors to be counterclockwise
    if polygon.exterior.is_ccw:
        polygon = orient_polygons(polygon,exterior_cw=True)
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

#TODO: how do we handle sub-regions? do we do an orchestration function?
def generate_spiral(iso_contours:list[LinearRing | list[LinearRing]] | list, distance:float,start:tuple[Point,bool] | None, origin_polygon:Polygon,verbose:bool, buffer_precision:int) -> LineString:
    visualize = True
    #Ensure clockwise orientation, convert all linearrings to linestrings
    for index, elem in enumerate(iso_contours):
        if LinearRing(elem).is_ccw:
            iso_contours[index] = LineString(elem.reverse())
        else:
            iso_contours[index] = LineString(elem)
    #generate spiral from start point candidate list until valid one has been found
    candidate_index = 0
    while candidate_index < len(iso_contours):
        spiral = []
        if not start:
            #pick outermost start point at best possible line if no start is provided
            previous_end_point, line_length, direction = find_start_point(iso_contours[0],candidate_index)
        else:
            #use provided start
            previous_end_point = start[0]
            direction = start[1]
        #offset point a distance opposite do given direction so outermost endpoint lands on start point
        previous_end_point = find_offset_point(iso_contours[0],previous_end_point,distance,not direction,None,3)
        iso_contour_lengths = 0
        for iso_contour in iso_contours:
            iso_contour_lengths += iso_contour.length
            #project previous endpoint onto current contour, making it I(p)
            previous_end_point = iso_contour.interpolate(iso_contour.project(previous_end_point))
            #find B(I(p))
            end_point = find_offset_point(iso_contour,previous_end_point,distance,direction,None,buffer_precision)
            #rotate contour for splitting
            iso_contour = rotate(iso_contour,end_point)
            if visualize:
                plotting.plot_line(iso_contour)
                plotting.plot_polygon(Point(iso_contour.coords[0]).buffer(distance*0.1))
                plotting.plot_line(previous_end_point,color="purple")
                plotting.plot_line(end_point,color="red")
                plt.show()
            #split contour and append spiral based on direction
            if direction:
                iso_contour, rest = split(iso_contour, previous_end_point).geoms
                spiral.extend(iso_contour.reverse().coords)
            else:
                rest, iso_contour = split(iso_contour, previous_end_point).geoms
                spiral.extend(iso_contour.coords)
            #current B(I(p)) is going to be p for next contour
            previous_end_point = end_point
            if visualize:
                plotting.plot_line(iso_contour,color="green")
                plotting.plot_line(rest,color="red")
                plotting.plot_points(end_point,color="blue")
                plotting.plot_line(Point(iso_contour.coords[0]),color="purple")
                plt.show()
        #spiral has been generated
        if visualize:
            plotting.plot_line(LineString(spiral))
            plt.show()
        #since the new connection lines between contours are distance long, these two lengths shoudl only differ by about 1*distance, which is the open part of the innermost contour.
        if iso_contour_lengths-LineString(spiral).length < distance*1.1:
            #check if spiral intersects deadzone, this is important especially for link lines.
            if deadzone_check(LineString(spiral),origin_polygon,verbose):
                #return if valid spiral has been generated
                return LineString(spiral)
        #try next start point otherwise
        candidate_index+=1
    #all candidates produced invalid spirals
    raise RuntimeError("[cfs_generation.generate_spiral]: Could not generate spiral.")