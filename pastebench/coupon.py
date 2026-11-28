"""Measure pad pitch, interior shade and stencil border on small inspection coupons."""
import numpy as np
from scipy.ndimage import binary_erosion, label

from .colour import luminance_from_frame
from .cover import share, summaries
from .deposits import deposition_threshold
from .spatial import read_polygon
from .stencil import bounded_openings, cutoffs, original_row, row_planes
from .values import integer, rounded, value_range


def pitch_read(frame,params):
    sample=original_row(frame,params)
    scale=frame.metadata.mm_per_pixel*1000
    target=value_range(params.get("nominal_pitch_um",500),"Reference pad pitch in µm",5,25000)
    threshold,minimum=cutoffs(params)
    entries=bounded_openings(sample,threshold,minimum)
    intervals=[]
    for first,second in zip(entries,entries[1:]):
        pitch=(second["centre_x"]-first["centre_x"])*scale
        intervals.append({"opening":first["opening"],"next_opening":second["opening"],
                          "pitch_um":rounded(pitch,4),"signed_error_um":rounded(pitch-target,4)})
    avg=rounded(np.median([row["pitch_um"] for row in intervals]),4) if intervals else None
    return {
        "title":"Aperture pitch check","annotation":sample.endpoints,
        "statistics":{"nominal_pitch_um":target,"measured_intervals":len(intervals),"median_pitch_um":avg},
        "intervals":intervals,"legend":"Centres refer to measured native optical openings on the inspected row."
    },row_planes(frame,sample,entries)


def paste_dim_regions(frame,params):
    outline,region=read_polygon(params.get("points"),frame.shape)
    luma,native=luminance_from_frame(frame)
    trimmed=integer(params.get("rim_px",1),"Excluded perimeter pixels",1,18)
    minimum=integer(params.get("minimum_pixels",3),"Minimum dark cluster size",1,1500)
    interior=binary_erosion(region,iterations=trimmed)
    known=interior & native
    dark=known & (luma<deposition_threshold(params))
    patch,count=label(dark)
    selected=summaries(patch,luma,frame.metadata.mm_per_pixel,minimum,75)
    keep=np.isin(patch,[item["patch"] for item in selected])
    return {
        "title":"Dim sites within a deposit","annotation":outline.tolist(),
        "statistics":{"original_interior_pixels":int(known.sum()),"dim_clusters":len(selected),
                      "dim_original_pixels":int(keep.sum()),"total_dark_candidates":int(count)},
        "dim_regions":selected,"legend":"Mapped dim sites are optical surface observations, not proof of internal voids."
    },{"main":np.where(known,luma,np.nan),"support":known,"selection":keep,"uncertain":interior & ~native}


def foil_rail(frame,params):
    outline,area=read_polygon(params.get("points"),frame.shape)
    luma,native=luminance_from_frame(frame)
    depth=integer(params.get("border_px",2),"Rail inspection strip width in pixels",1,20)
    ceiling=value_range(params.get("maximum_foil_light",.25),"Opaque foil ceiling",.01,.9)
    rail=area & ~binary_erosion(area,iterations=depth)
    known=rail & native
    exception=known & (luma>ceiling)
    rows=[]
    for row in np.flatnonzero(rail.any(axis=1)):
        n=int(rail[row].sum())
        had=int(known[row].sum())
        rows.append({"original_row":int(row),"requested":n,"observed":had,
                     "unexpected_bright":int(exception[row].sum()),"coverage":share(had,n)})
    return {
        "title":"Stencil rail light leaks","annotation":outline.tolist(),
        "statistics":{"rail_pixels":int(rail.sum()),"measured_rail_pixels":int(known.sum()),
                      "unexpected_rail_light_pixels":int(exception.sum())},
        "rows":rows,"legend":"Bright rail points are observable departures. Missing original rail pixels remain separate."
    },{"main":np.where(known,luma,np.nan),"support":known,"selection":exception,"uncertain":rail & ~native}
