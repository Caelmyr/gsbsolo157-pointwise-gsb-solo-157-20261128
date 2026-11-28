"""Measure through-light openings and opaque ligaments on original stencil scans."""
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import label

from .colour import luminance_from_frame
from .cover import summaries
from .spatial import image_points, read_polygon
from .values import InputError, integer, rounded, value_range


@dataclass(frozen=True)
class StencilRow:
    row: int
    left: int
    right: int
    luminous: np.ndarray
    observed: np.ndarray

    @property
    def endpoints(self):
        return [[self.left, self.row], [self.right, self.row]]


def original_row(frame, params):
    height, width = frame.shape
    points = params.get("points") or [[0, height//2], [width-1, height//2]]
    marks = image_points(points, frame.shape, "Horizontal stencil profile", 2, 2)
    columns = np.clip(np.rint(marks[:, 0]).astype(int),0,width-1)
    rows = np.clip(np.rint(marks[:, 1]).astype(int),0,height-1)
    left, right = sorted(columns.tolist())
    if rows[0] != rows[1] or right-left < 4:
        raise InputError("Choose a horizontal line at least five pixels wide.")
    row = int(rows[0])
    light, native = luminance_from_frame(frame)
    return StencilRow(row, left, right, light[row, left:right+1], native[row, left:right+1])


def runs(mask):
    change = np.flatnonzero(np.diff(np.r_[False,mask,False]))
    return zip(change[::2], change[1::2], strict=True)


def cutoffs(params):
    threshold = value_range(params.get("open_light", .42), "Through-light cutoff", .01, .99)
    size = integer(params.get("minimum_open_px", 5), "Minimum visible aperture width", 1, 150)
    return threshold, size


def bounded_openings(profile, threshold, minimum=1):
    lit = profile.observed & (profile.luminous >= threshold)
    rows = []
    for start, stop in runs(lit):
        if start == 0 or stop == len(lit) or stop-start < minimum:
            continue
        if not (profile.observed[start-1] and profile.observed[stop]):
            continue
        row = profile.row
        first, last = int(profile.left+start), int(profile.left+stop-1)
        rows.append({
            "opening":len(rows)+1, "first":[first,row], "last":[last,row],
            "centre_x":rounded((first+last)/2,3), "width_px":last-first+1,
            "mean_transmission":rounded(profile.luminous[start:stop].mean(),5),
        })
    return rows


def row_planes(frame, profile, marks):
    field = np.full(frame.shape, np.nan)
    support = np.zeros(frame.shape, dtype=bool)
    selected = np.zeros_like(support)
    x = slice(profile.left, profile.right+1)
    support[profile.row,x] = profile.observed
    field[profile.row,x] = np.where(profile.observed,profile.luminous,np.nan)
    for entry in marks:
        selected[profile.row,entry["first"][0]:entry["last"][0]+1] = True
    return {"main":field,"support":support,"selection":selected,"path":support}


def aperture_ledger(frame, params):
    profile = original_row(frame, params)
    threshold, minimum = cutoffs(params)
    openings = bounded_openings(profile,threshold,minimum)
    for item in openings:
        item["width_um"] = rounded(item["width_px"]*frame.metadata.mm_per_pixel*1000,4)
    largest = max(openings,key=lambda item:item["width_px"],default=None)
    guidance = None
    if largest is not None:
        guidance = {"first":largest["first"],"last":largest["last"],
                    "scale_mm":frame.metadata.mm_per_pixel,"grid":list(frame.shape)}
    report = {
        "title":"Stencil aperture ledger","annotation":profile.endpoints,
        "statistics":{"original_stations":int(profile.observed.sum()),"listed_openings":len(openings),
                      "widest_opening_um":largest["width_um"] if largest else None},
        "openings":openings,"guidance":guidance,
        "legend":"Keeps measured bright openings bracketed by observed darker foil. Width is measured in the selected row."
    }
    return report,row_planes(frame,profile,openings)


def transmission_profile(frame, params):
    profile=original_row(frame,params)
    threshold,size=cutoffs(params)
    marks=bounded_openings(profile,threshold,size)
    light=profile.luminous[profile.observed]
    if not len(light):
        raise InputError("This line has no original stencil readings.")
    return {
        "title":"Stencil transmission profile","annotation":profile.endpoints,
        "statistics":{"original_stations":len(light),"mean_transmission":rounded(light.mean(),5),
                      "original_bright_stations":int((light>=threshold).sum())},
        "profile":{"original_column":list(range(profile.left,profile.right+1)),
                   "luminance":[rounded(v,5) if seen else None for v,seen in zip(profile.luminous,profile.observed,strict=True)]},
        "legend":"Displays original relative light on the selected foil row."
    },row_planes(frame,profile,marks)


def web_ledger(frame, params):
    profile=original_row(frame,params)
    threshold,minimum=cutoffs(params)
    openings=bounded_openings(profile,threshold,minimum)
    reports=[]
    for first,second in zip(openings,openings[1:]):
        left=first["last"][0]+1
        right=second["first"][0]
        bounds=slice(left-profile.left,right-profile.left)
        expected=right-left
        known=profile.observed[bounds]
        dark=known&(profile.luminous[bounds]<threshold)
        reports.append({"first_opening":first["opening"],"next_opening":second["opening"],
                        "columns_between_openings":expected,"foil_columns":int(dark.sum()),
                        "original_columns":int(known.sum()),"uninterrupted_foil":bool(dark.all() and expected)})
    return {
        "title":"Inter-aperture web ledger","annotation":profile.endpoints,
        "statistics":{"listed_openings":len(openings),"spaces_between":len(reports),
                      "complete_foil_webs":sum(row["uninterrupted_foil"] for row in reports)},
        "webs":reports,"legend":"Tallies measured foil between reported openings. Smaller openings remain visible in the original profile."
    },row_planes(frame,profile,openings)


def aperture_field(frame, params):
    outline,region=read_polygon(params.get("points"),frame.shape)
    luminance,native=luminance_from_frame(frame)
    threshold,minimum=cutoffs(params)
    supported=region & native
    signal=supported & (luminance>=threshold)
    patches,count=label(signal)
    features=summaries(patches,luminance,frame.metadata.mm_per_pixel,minimum,80)
    occupied=np.isin(patches,[item["patch"] for item in features])
    for item in features:
        item["area_sq_um"]=rounded(item.pop("area_mm2")*1e6,4)
    return {
        "title":"Stencil aperture areas","annotation":outline.tolist(),
        "statistics":{"measured_pixels":int(supported.sum()),"reported_apertures":len(features),
                      "detected_apertures":int(count),"retained_open_pixels":int(occupied.sum())},
        "apertures":features,"legend":"Uses native bright through-light; missing detector pixels cannot certify an opening."
    },{"main":np.where(supported,luminance,np.nan),"support":supported,"selection":occupied,"uncertain":region & ~native}
