"""Inspect same-grid, two-dimensional optical evidence on printed solder paste."""
import numpy as np
from scipy.ndimage import label

from .colour import luminance_from_frame
from .cover import share, summaries
from .spatial import image_points, read_polygon
from .values import InputError, integer, mapping, rounded, value_range


def deposition_threshold(params):
    return value_range(params.get("paste_light",.35),"Paste brightness cutoff",.01,.99)


def transfer_marks(frame,params):
    recorded=params.get("aperture")
    if recorded is None:
        points=params.get("points")
        if points is None:
            height,width=frame.shape
            points=[[width//3,height//2],[width//2,height//2]]
    else:
        reference=mapping(recorded,"Saved aperture")
        if reference.get("grid")!=list(frame.shape):
            raise InputError("Choose stencil and print photographs already on the same grid.")
        scale=value_range(reference.get("scale_mm"),"Saved aperture pixel size",.001,10)
        if abs(scale/frame.metadata.mm_per_pixel-1)>.005:
            raise InputError("Use equal pixel spacing for the stencil and print photographs.")
        points=[reference.get("first"),reference.get("last")]
    endpoints=image_points(points,frame.shape,"Aperture strip",2,2)
    if round(endpoints[0,1])!=round(endpoints[1,1]):
        raise InputError("Use a row through the actual print.")
    h,w=frame.shape
    x0,x1=sorted(np.clip(np.rint(endpoints[:,0]).astype(int),0,w-1).tolist())
    return min(max(0,round(endpoints[0,1])),h-1),x0,x1


def paste_transfer(frame, params):
    row,left,right=transfer_marks(frame,params)
    luma,native=luminance_from_frame(frame)
    target=np.zeros(frame.shape,dtype=bool)
    target[row,left:right+1]=True
    observed=target & native
    deposit=observed & (luma>=deposition_threshold(params))
    old=int(observed.sum())
    total=int(target.sum())
    prints=int(deposit.sum())
    order=params.get("reflow_order_id")
    order_note=""
    if order is not None:
        from .values import record_id
        record_id(order,"reflow work order")
        order_note=f" Linked to saved reflow work order {order[:8]}."
    return {
        "title":"Pad transfer check","annotation":[[left,row],[right,row]],
        "statistics":{"expected_aperture_pixels":total,"original_stations":old,
                      "paste_bright_pixels":prints,"native_coverage":share(old,total),
                      "paste_share_of_measured":share(prints,old),
                      "apparent_paste_length_um":rounded(prints*frame.metadata.mm_per_pixel*1000,4)},
        "reflow_order_id":order,
        "legend":"Checks native optical response inside the original stencil opening. This line does not measure deposit height."+order_note
    },{"main":np.where(observed,luma,np.nan),"support":observed,"selection":deposit,"uncertain":target & ~native}


def paste_footprint(frame, params):
    outline,area=read_polygon(params.get("points"),frame.shape)
    luma,native=luminance_from_frame(frame)
    support=area & native
    threshold=deposition_threshold(params)
    layer=support & (luma>=threshold)
    spacing=frame.metadata.mm_per_pixel
    return {
        "title":"Printed deposit footprint","annotation":outline.tolist(),
        "statistics":{"observed_pixels":int(support.sum()),"bright_pixels":int(layer.sum()),
                      "bright_plane_area_sq_um":rounded(layer.sum()*spacing**2*1e6,4),
                      "observed_fraction":share(support.sum(),area.sum())},
        "legend":"Projected bright area only, in square micrometres. Height is not inferred from a colour frame."
    },{"main":np.where(support,luma,np.nan),"support":support,"selection":layer,"uncertain":area & ~native}


def deposit_bridges(frame,params):
    outline,area=read_polygon(params.get("points"),frame.shape)
    luma,native=luminance_from_frame(frame)
    available=area & native
    bright=available & (luma>=deposition_threshold(params))
    _,width=frame.shape
    cut=integer(params.get("split_column",width//2),"Separating column",1,width-2)
    components,count=label(bright)
    before=set(np.unique(components[:,:cut]))
    after=set(np.unique(components[:,cut+1:]))
    bridge=(before & after) - {0}
    found=np.isin(components,sorted(bridge))
    return {
        "title":"Possible paste bridging","annotation":outline.tolist(),
        "statistics":{"original_pixels":int(available.sum()),"bright_regions":int(count),
                      "spanning_regions":len(bridge),"spanning_pixels":int(found.sum()),
                      "split_original_column":cut},
        "bridges":summaries(components*found,luma,frame.metadata.mm_per_pixel,1,70),
        "legend":"Flags connected original bright regions crossing the selected pad split. Electrical continuity is not tested."
    },{"main":np.where(available,luma,np.nan),"support":available,"selection":found,"uncertain":area & ~native}


def deposit_repeat(first,second,params):
    if first.shape!=second.shape or abs(first.metadata.mm_per_pixel/second.metadata.mm_per_pixel-1)>.005:
        raise InputError("Choose original inspection photographs on the same detector grid and scale.")
    outline,area=read_polygon(params.get("points"),first.shape)
    light_a,native_a=luminance_from_frame(first)
    light_b,native_b=luminance_from_frame(second)
    paired=area & native_a & native_b
    threshold=deposition_threshold(params)
    initial=paired & (light_a>=threshold)
    current=paired & (light_b>=threshold)
    added=current & ~initial
    lost=initial & ~current
    return {
        "title":"Paste repeat light coverage","annotation":outline.tolist(),
        "statistics":{"paired_original_pixels":int(paired.sum()),"bright_in_both":int((initial&current).sum()),
                      "bright_only_first":int(lost.sum()),"bright_only_repeat":int(added.sum())},
        "legend":"Compares measured paste brightness in two inspected images on their existing shared grid."
    },{"main":np.where(paired,light_b-light_a,np.nan),"support":paired,"selection":added|lost,"uncertain":area & ~paired}
