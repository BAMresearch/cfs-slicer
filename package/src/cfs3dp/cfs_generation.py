from shapely import LineString, LinearRing, MultiPoint, MultiLineString, Polygon, Point, minimum_bounding_radius, dwithin,oriented_envelope, split, plotting, orient_polygons, remove_repeated_points, shortest_line, line_merge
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
                        Point(point).buffer(distance,quad_segs=2**buffer_precision).exterior.intersection(p.exterior).geom_type == "MultiPoint"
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

def find_start_point(line: LineString | LinearRing, candidate_index) -> tuple[Point, float,bool]:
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

def find_line(lines: MultiLineString | LineString, point:Point) -> LineString:
    """
    Finds line that point given point is on from given lines.
    :param lines: Lines to be searched
    :param point: Point on target line
    :return: Correct line on success, None on failure.
    """
    #merge any overlapping lines to prevent multiple lines containing point
    lines = line_merge(lines)
    if lines.geom_type == "LineString":
        return lines
    else:
        for line in lines.geoms:
            # correct line found. use dwithin instead of intersects to eliminate float errors.
            if dwithin(line,point,1e-6):
                return line
    #if not found, return empty LineString
    return LineString()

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
    chosen_line = find_line(line.intersection(origin_point.buffer(distance,quad_segs=2**buffer_precision)), origin_point)
    if chosen_line.is_empty:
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

#todo: implement link-alignment stuff. have all links aligned (stairs) or placed randomly, or avoid sharp corners etc etc
def connect_lines(l1:LinearRing, l2:LinearRing, distance:float, origin_polygon:Polygon, verbose:bool, buffer_precision:int) -> LinearRing:
    visualize = False

    #ensure counterclockwise orientation
    if l1.is_ccw:
        l1 = l1.reverse()
    if l2.is_ccw:
        l2 = l2.reverse()
    if visualize:
        plotting.plot_line(l1)
        plotting.plot_line(l2,color="purple")
    # find candidate points for contour connection.
    # list of type (Point, length of longer adjacent line). used for sorting.
    connection_candidate_points = []
    for index, elem in enumerate(l1.coords):
        #candidate points need to be reasonably close to branch and not intersect deadzone.
        if Point(elem).distance(l2) < 1.2*distance and deadzone_check(shortest_line(Point(elem), l2),origin_polygon,verbose):
            #add candidate point to list
            connection_candidate_points.append((Point(elem),round(max(Point(l1.coords[index-1]).distance(Point(elem)),Point(l1.coords[(index + 1)%len(l1.coords)]).distance(Point(elem))),4)))
            if visualize: plotting.plot_points(connection_candidate_points[-1][0],color="green")
        #check line midpoints for lines longer than distance
        #TODO: we could do l1.segmentize(distance) to have a bunch more points for long lines. how would that impact performance? is that worth it? find edge-cases!
        #TODO: first result: midpoints make for nice symmetry. if we do segmentize, we might want to order the candidate list from the center outwards.
        if Point(l1.coords[index-1]).distance(Point(elem)) > distance:
            midpoint = LineString([Point(l1.coords[index-1]),Point(elem)]).interpolate(0.5,normalized=True)
            if midpoint.distance(l2) < 1.2 * distance and deadzone_check(shortest_line(midpoint, l2),origin_polygon, verbose):
                connection_candidate_points.append((midpoint, round(max(Point(l1.coords[index - 1]).distance(midpoint),Point(l1.coords[(index + 1)%len(l1.coords)]).distance(midpoint)), 4)))
                if visualize: plotting.plot_points(midpoint,color="green")
    if verbose: print("[cfs_generation.connect_lines]: Candidate points: ",len(connection_candidate_points))
    if visualize: plt.show()
    #sort candidate points by closest to l2, then by longest adjacent line.
    #TODO: do more with sorting. we could make two lists, one with points that have clearance around it to drive away from sharp corners, or give a reference point and go from there.
    connection_candidate_points.sort(key=lambda x: (round(Point(x[0]).distance(l2),4),-x[1]))
    #test each candidate point
    c_num = 0
    while(True):
        if c_num>=len(connection_candidate_points):
            raise RuntimeError("[cfs_generation.connect_lines]: All valid candidates tried, no valid connection point found.") #TODO: return [], discard l2. maybe add a parameter "discard"? discarding only useful in region assembly, not contour connection.
        #connection line midpoints
        l1_midpoint = Point(connection_candidate_points[c_num][0])
        l2_midpoint = Point(shortest_line(l1_midpoint, l2).coords[-1])
        #clip lines with distance circles, this yields link lines with connection points at its ends. since the total connection should be distance in diameter and we buffer to each side, distance/" is used.
        l1_link_line = find_line(l1_midpoint.buffer(distance/2,quad_segs=2**buffer_precision).intersection(l1),l1_midpoint)
        l2_link_line = find_line(l2_midpoint.buffer(distance/2, quad_segs=2**buffer_precision).intersection(l2),l2_midpoint)
        if l1_link_line.is_empty or l2_link_line.is_empty:
            c_num += 1
            if verbose: print("[cfs_generation.connect_lines]: No link lines found. Retrying at candidate ", c_num," of ", len(connection_candidate_points), ".")
            if visualize:
                plotting.plot_line(l1)
                plotting.plot_line(l2,color="purple")
                plotting.plot_line(shortest_line(l1_midpoint, l2),color="yellow")
                plt.show()
            continue
        #get connection points from lines
        l1_start = Point(l1_link_line.coords[0])
        l1_end = Point(l1_link_line.coords[-1])
        #pick inverted points for l2 so start- and end-points can be connected together
        l2_start = Point(l2_link_line.coords[0])
        l2_end = Point(l2_link_line.coords[-1])
        if visualize:
            plotting.plot_line(l1)
            plotting.plot_line(l2, color="purple")
            plotting.plot_line(l1_link_line, color="orange")
            plotting.plot_line(l2_link_line, color="orange")
            plt.show()
        #check if connection points are correctly spaced. leave a little tolerance for float errors.
        if l1_start.distance(l1_end) < distance*0.99 or l2_start.distance(l2_end) < distance*0.99:
            if verbose: print("[cfs_generation.connect_lines]: Connection points too close at ",l1_start.distance(l1_end)," and ",l2_start.distance(l2_end),"! Trying scaffold clipping.")
            #clip lines again from scaffold line to find correctly spaced connection points
            l1_scaffold = LineString([l1_start, l1_end])
            l2_scaffold = LineString([l2_start, l2_end])
            l1_link_line = find_line(l1_scaffold.interpolate(0.5, normalized=True).buffer(distance / 2).intersection(l1), l1_midpoint)
            l2_link_line = find_line(l2_scaffold.interpolate(0.5,normalized=True).buffer(distance/2).intersection(l2),l2_midpoint)
            if l1_link_line.is_empty or l2_link_line.is_empty:
                c_num+=1
                if verbose: print("[cfs_generation.connect_lines]: Scaffold clipping failed: couldnt find link line. Retrying at candidate ",c_num, " of ", len(connection_candidate_points), ".")
                continue
            l1_start = Point(l1_link_line.coords[0])
            l1_end = Point(l1_link_line.coords[-1])
            l1_midpoint = l1_link_line.interpolate(0.5, normalized=True)
            l2_start = Point(l2_link_line.coords[0])
            l2_end = Point(l2_link_line.coords[-1])
            l2_midpoint = l2_link_line.interpolate(0.5, normalized=True)
            if l1_start.distance(l1_end) < distance*0.99 or l2_start.distance(l2_end) < distance*0.99:
                c_num+=1
                if verbose: print("[cfs_generation.connect_lines]: Scaffold clipping failed: points too close. Retrying at candidate ", c_num," of ", len(connection_candidate_points), ".")
                if visualize:
                    plotting.plot_line(l1)
                    plotting.plot_line(l2, color="purple")
                    plotting.plot_line(l1_scaffold, color="red")
                    plotting.plot_line(l2_scaffold, color="red")
                    plotting.plot_line(l1_link_line, color="orange")
                    plotting.plot_line(l2_link_line, color="orange")
                    plt.show()
                continue
            else:
                if verbose: print("[cfs_generation.connect_lines]: Scaffold clipping succeeded!")
        # create connection lines. intersecting lines mean points need to be swapped.
        if LineString([l1_start, l2_start]).intersects(LineString([l2_end, l1_end])):
            if verbose: print("[cfs_generation.connect_lines]: Connection lines intersect. Swapping points.")
            if visualize:
                plotting.plot_line(l1)
                plotting.plot_line(l2)
                plotting.plot_line(LineString([l1_start, l2_start]),color="green")
                plotting.plot_line(LineString([l2_end, l1_end]),color="red")
                plt.show()
            connection_1 = LineString([l1_start, l2_end])
            connection_2 = LineString([l2_start, l1_end])
            swapped = True
        else:
            connection_1 = LineString([l1_start, l2_start])
            connection_2 = LineString([l2_end, l1_end])
            swapped = False
        #ensure connection lines are not much longer than distance
        if connection_1.length>distance*1.2 or connection_2.length>distance*1.2:
            c_num+=1
            if verbose: print("[cfs_generation.connect_lines]: Connection lines too long at ",connection_1.length," and", connection_2.length,"! Retrying at candidate ", c_num," of ", len(connection_candidate_points), ".")
            if visualize:
                plotting.plot_line(l1)
                plotting.plot_line(l2,color="purple")
                plotting.plot_line(connection_1, color="green")
                plotting.plot_line(connection_2, color="red")
                plotting.plot_line(shortest_line(l1_midpoint, l2), color="yellow")
                plt.show()
            continue
        # check deadzones of buffered connection lines. since the line gets buffered to both sides, dis/2 is used for a total width of dis.
        if not deadzone_check(connection_1.buffer(distance/2).exterior,origin_polygon,verbose) and deadzone_check(connection_2.buffer(distance/2).exterior,origin_polygon,verbose):
            c_num+=1
            if verbose: print("[cfs_generation.connect_lines]:  Connection lines intersect deadzone! Retrying at candidate ", c_num," of ", len(connection_candidate_points), ".")
            if visualize:
                plotting.plot_line(l1)
                plotting.plot_line(l2, color="purple")
                for elem in origin_polygon.interiors:
                    plotting.plot_polygon(Polygon(elem), color="red")
                plotting.plot_line(connection_1, color="yellow")
                plotting.plot_line(connection_2, color="yellow")
                plotting.plot_line(connection_1.buffer(distance / 2).exterior, color="orange")
                plotting.plot_line(connection_2.buffer(distance / 2).exterior, color="orange")
                plt.show()
            continue
        else:
            if verbose: print("[cfs_generation.connect_lines]: Valid connection found!\n")
            if visualize:
                plotting.plot_line(l1)
                plotting.plot_line(l2, color="purple")
                plotting.plot_line(shortest_line(l1_midpoint, l2), color="yellow")
                plotting.plot_line(l1_midpoint.buffer(distance/2).exterior, color="yellow")
                plotting.plot_line(l2_midpoint.buffer(distance/2).exterior, color="yellow")
                plotting.plot_line(l1_link_line, color="orange")
                plotting.plot_line(l2_link_line, color="orange")
                plotting.plot_line(connection_1, color="green")
                plotting.plot_line(connection_2, color="green")
                plt.show()
            break
    #rotate lines to connection start points
    l1 = rotate(l1,l1_start)
    l2 = rotate(l2,l2_start)
    #split lines for connecting
    rest, l1 = split(LineString(l1),l1_end).geoms
    rest, l2 = split(LineString(l2),l2_end).geoms
    #connect lines.
    if swapped:
        connected_lines = LinearRing(list(l1.coords)+list(l2.coords))
    else:
        # l2 needs to be reversed for correct connection.
        connected_lines = LinearRing(list(l1.coords)+list(l2.reverse().coords))
    if visualize:
        plotting.plot_line(connected_lines)
        plt.show()
    return connected_lines

#TODO: this doenst to the initial distance/2 clip we need for 3d printed layers! we need to do this in whatever function calls it.
#TODO: do we need the clockwise checking?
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
#TODO: reminder: since we assemble from outer to inner, we always know that direction=True points inwards, no matter if its clockwise or not.
#TODO: we could do fermat-spiral generation right here as well, would be easier to archieve double stairs if we knew the link points back from spiral generation
def generate_spiral(iso_contours:list[LinearRing | list[LinearRing]] | list, distance:float,start:tuple[Point,bool] | None, origin_polygon:Polygon,verbose:bool ,buffer_precision:int) -> LineString:
    visualize = False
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
            #use provided start. project onto contour to support startpoints not exactly placed on contour.
            previous_end_point = iso_contours[0].interpolate(iso_contours[0].project(start[0]))
            direction = start[1]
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
                plotting.plot_polygon(Point(iso_contour.coords[0]).buffer(distance*0.1,quad_segs=2**buffer_precision))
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
        print(candidate_index)
        candidate_index+=1
    #all candidates produced invalid spirals. TODO: return [] so spiral gets discarded
    raise RuntimeError("[cfs_generation.generate_spiral]: Could not generate spiral.")

#todo: make use of link alignment settings in connect_lines
def generate_fermat_spiral_clean(iso_contours:list[LinearRing | list[LinearRing]] | list, distance:float,start:tuple[Point,bool] | None, origin_polygon:Polygon,verbose:bool ,buffer_precision:int) -> LinearRing:
    ##### clean connection with deadzone, intersection and proper distance checking
    prev = iso_contours[0]
    iso_contours_length = prev.length
    for elem in iso_contours[1:]:
        prev = connect_lines(prev, elem, distance, origin_polygon, verbose, buffer_precision)
        iso_contours_length += elem.length
    print(iso_contours_length)
    print(prev.length)
    print(prev.length-iso_contours_length)
    return prev

def generate_fermat_spiral(spiral:LineString, distance:float, p_out:Point, origin_polygon:Polygon, verbose:bool, buffer_precision:int) -> LineString:
    visualize = False




    pass
