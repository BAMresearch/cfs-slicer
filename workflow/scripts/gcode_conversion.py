# imports
import json
import re
import sys
import warnings

import fullcontrol as fc
import numpy as np

# input vars
dataset = str(sys.argv[1])
paths = list(sys.argv[3:])
# sort path list by slice number
paths.sort(
    key=lambda a: int(
        re.fullmatch(r"Slice_(\d+)_CFS\.txt", a.split("/")[-1].split(",")[0]).group(
            1
        )
    )
)

# read settings from json
f = open(sys.argv[2])
settings = json.load(f)
f.close()
layer_height = float(settings["extrusion_height"])

# evaluate optional settings
tc_bool = True if "TC_Tool" in settings and eval(settings["TC_TOOL"]) else False
high_start = True if "high_start" in settings and eval(settings["high_start"]) else False
f = open(dataset + "/stl_config.json")
stl_cfg = json.load(f)
f.close()
f = open(dataset + "/spiral_config.json")
spiral_cfg = json.load(f)
f.close()
if settings["extrusion_height"] != stl_cfg["layer_height_mm"]:
    print(
        "\nWARNING:\nSpecified extrusion height does not match slicing layer height! This can result in severe over/underextrusion, print separation or print failure. \n Extrusion height: "
        + settings["extrusion_height"]
        + " layer height: "
        + stl_cfg["layer_height_mm"]+"\n"
    )
if settings["extrusion_width"] != spiral_cfg["distance_mm"]:
    warnings.warn(
        "\nWARNING:\nSpecified extrusion width does not match spiral line distance! This can result in severe over/underextrusion. \n Extrusion width: "
        + settings["extrusion_width"]
        + " line distance: "
        + spiral_cfg["distance_mm"]+"\n"
    )
print("gcode_conversion: settings loaded.")

#TODO
"""
    TODO:
    - z move at layer change without extrusion or xy
    - layer change comments and retraction
    - fix first high move extruding already
"""
z_first_layer = float(settings["extrusion_height"])
z = z_first_layer
total_path = []
for cfs in paths:
    # import path
    print("gcode_conversion: processing", cfs.split("/")[-1])
    f = open(cfs)
    fr = f.read()
    # skip emtpy lists
    if len(fr) == 0:
        continue
    fr = fr[:-1].split(";")

    # convert path to steps
    steps = []
    for index, step in enumerate(fr):
        point = step.split(",")
        steps.append(fc.Point(x=float(point[0]), y=float(point[1]), z=z))

    # calculate geometry offset vector from first layer
    if z == z_first_layer:
        # calculate maximal object length for primer sizing
        fl = [tuple(map(float, p.split(","))) for p in fr]
        max_distance = max(
            ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5
            for i, (x1, y1) in enumerate(fl)
            for x2, y2 in fl[i + 1 :]
        )

        # calculate lengths of object by sorting the path by coordinate
        tosort = steps.copy()
        tosort.sort(key=lambda x: x.x, reverse=True)
        maxlen_x = abs(tosort[-1].x - tosort[0].x)
        tosort.sort(key=lambda y: y.y, reverse=True)
        maxlen_y = abs(tosort[-1].y - tosort[0].y)
        gshift = [float(i) for i in settings["geometry_offset"].split(",")]
        gshift_vec = fc.Vector(
            x=gshift[0] - maxlen_x / 2, y=gshift[1] - maxlen_y / 2, z=gshift[2]
        )
        del settings["geometry_offset"]
        layerwidth = float(settings["extrusion_width"])
        midpoint = (gshift[0], gshift[1])
        # calculate starting angle of spiral so connection to path doesnt intersect
        spiral_angle = np.arctan2(
            steps[0].y + gshift_vec.y - midpoint[1],
            steps[0].x + gshift_vec.x - midpoint[0],
        )

    # the midpoint of the geometry is placed at geometry_offset
    steps = fc.move(
        steps,
        gshift_vec,
    )

    # layer change code for all layers. this is the START of the curent layers gcode
    total_path.append(fc.GcodeComment(text="LAYER_CHANGE"))
    total_path.append(fc.GcodeComment(text="Z:" + str(z + gshift[2])))
    # layer change code for all layers >0
    if z > z_first_layer:
        total_path.append(fc.PrinterCommand(id="retract"))
        # raise z to current layer
        total_path.append(fc.Point(z=z))
        # move to first point without extruding
        total_path.append(fc.Extruder(on=False))
        # move z up first, then to xy
        total_path.append(fc.Point(z=steps[0].z))
        total_path.append(fc.Point(x=steps[0].x, y=steps[0].y))
        total_path.append(fc.Extruder(on=True))
        total_path.append(fc.PrinterCommand(id="unretract"))

    # add steps to total path
    total_path.extend(steps)
    # increase layer height
    z += layer_height

# insert primer with same distance as in path
pi = 0
if eval(settings["primer"]):
    pi = 1
    print("gcode_conversion: inserting primer.")
    # generate skirt spiral - start point closest to start point of structure
    primer = [fc.GcodeComment(text="PRIMER START")]
    primer.extend(
        fc.spiralXY(
            fc.Point(x=gshift[0], y=gshift[1], z=z_first_layer + gshift[2]),
            max_distance / 2 + 10 * layerwidth,
            max_distance // 2 + 8 * layerwidth,
            spiral_angle,
            3,
            128,
        )
    )
    primer.append(fc.GcodeComment(text="PRIMER END"))
    # add primer in front of path
    primer.extend(total_path)
    total_path = primer
del settings["primer"]

# initial high move
if high_start and eval(settings["high_start"]):
    high_move = [
        fc.GcodeComment(text="INITIAL HIGH Z MOVE BEGIN"),
        fc.Extruder(on=False),
        fc.Point(x=total_path[pi].x, y=total_path[pi].y, z=50), fc.Point(z=total_path[pi].z),
        fc.Extruder(on=True),
        fc.GcodeComment(text="INITIAL HIGH Z MOVE END")
    ]
    # if primer exists, index 0 is a primer gcode comment, so 1 is used instead
    high_move.extend(total_path)
    total_path = high_move
    del settings["high_start"]

# transform to string
print("gcode_conversion: transforming to string.")
gs = fc.transform(
    total_path,
    "gcode",
    fc.GcodeControls(
        printer_name="generic", initialization_data=settings, include_date=False
    ),
)

print("gcode_conversion: adding extra gcode snippets.")
# add generic end gcode
gs = gs + "\nG1 E-2\nG91\nG0 Z10\nG90"

# add custom start gcode
if eval(settings["start_gcode"]):
    f = open(dataset + "/start.gcode", "r")
    s_gc = f.read()
    gs = "; CUSTOM START GCODE\n" + s_gc + "\n;BEGINNING OF FULLCONTROL CODE\n" + gs
del settings["start_gcode"]

# insert Toolchanger Tool ID
if tc_bool:
    gs = "\n; TOOLCHANGE TOOL ID\n" + settings["TC_Tool"] + "\n" + gs
    del settings["TC_Tool"]

# add generic end gcode
gs = (
    gs
    + "\n;END OF FULLCONTROL CODE\nM83 ; extruder relative mode\nG1 E-5 ;retract to stop material flow\nG91 ; relative coordinates\nG0 Z10 ; raise z slightly\nG90 ; absolute coordinates\nG0 X0 Y150 F4000"
)

# save
print("gcode_conversion: exporting gcode.", end="")
f = open(dataset + "/Results/GCode/path.gcode", "w+")
f.write(gs)
f.close()