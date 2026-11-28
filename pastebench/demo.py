"""Procedural stencil and print reference photographs for the original detector workbench."""
from datetime import datetime,timedelta,timezone

import numpy as np
from PIL import Image,ImageDraw

from .frame import Frame,Scene


TRAINING_SOURCE="pastebench-sg4-procedural-coupon-v1"
TRAINING_LABEL="SG-4 · Synthetic stencils and test print"
WIDTH,HEIGHT=466,288
PADS=((82,16),(119,12),(151,20),(193,14),(236,18),(281,13),(317,20),(367,14))
ROWS=(91,156,219)


def draw_array(drawing,row,condition):
    for index,(x,width) in enumerate(PADS):
        y0,y1=row-9,row+9
        if condition in (0,1):
            opening=(232,230,212) if index%2 else (245,234,207)
            drawing.rectangle((x,y0,x+width-1,y1),fill=opening)
            if condition==1 and index==1 and row==156:
                drawing.rectangle((x+2,y0,x+4,y1-1),fill=(95,84,68))
        else:
            drawing.rectangle((x-2,y0-1,x+width+1,y1+1),fill=(119,87,44))
            edge=x+width-(1 if index%3==0 else 3)
            if condition==3 and index==3 and row==156:
                edge-=4
            drawing.rounded_rectangle((x,y0+1,edge,y1-1),radius=2,fill=(199,201,181))
            drawing.line((x+2,y0+4,max(x+2,edge-2),y0+4),fill=(224,216,185))
            if index==4 and row==156:
                drawing.rectangle((x+5,y0+3,x+7,y0+5),fill=(41,61,57))


def coupon_image(condition):
    is_stencil=condition in (0,1)
    plate=(58,64,69) if is_stencil else (29,60,59)
    stock=(38,40,45) if is_stencil else (30,44,49)
    image=Image.new("RGB",(WIDTH,HEIGHT),stock)
    d=ImageDraw.Draw(image)
    d.rectangle((25,45,439,242),fill=plate,outline=(124,135,136),width=2)
    if not is_stencil:
        for row in ROWS:
            for x,width in PADS:
                d.line((x+width//2,row-10,x+width//2,row-24),fill=(125,85,45),width=2)
                d.line((x+width//2,row-24,x+width//2+10,row-30),fill=(114,81,43),width=2)
    for index,row in enumerate(ROWS):
        draw_array(d,row,condition)
        d.text((35,row-5),str(index+1),fill=(165,186,184))
    for x,y in ((45,62),(418,62),(45,224),(418,224)):
        d.ellipse((x-4,y-4,x+4,y+4),fill=(184,177,142),outline=(87,106,111))
    d.line((31,257,179,257),fill=(126,144,151),width=1)
    for x in (31,68,105,142,179):
        d.line((x,253,x,261),fill=(126,144,151),width=1)
    d.text((25,20),"SG-4 / STENCIL BACKLIGHT" if is_stencil else "SG-4 / REFLECTED TEST PRINT",fill=(219,228,214))
    d.text((288,259),"SYNTHETIC INSPECTION COUPON",fill=(175,185,181))
    pixels=np.asarray(image).astype(float)
    rng=np.random.default_rng(877+condition)
    pixels+=rng.normal(0,1.7 if is_stencil else 2.1,size=(HEIGHT,WIDTH))[...,None]
    return np.rint(np.clip(pixels,0,255)).astype(np.uint8)


def survey_frames():
    captured=datetime(2026,11,24,9,30,tzinfo=timezone.utc)
    names=["SG-4 · Stencil backlight","SG-4 · Stencil repeat","SG-4 · Test print","SG-4 · Print repeat"]
    frames=[]
    for index,name in enumerate(names):
        original=np.ones((HEIGHT,WIDTH),dtype=bool)
        if index in (1,3):
            original[205:225,324:328]=False
        is_stencil=index<2
        record=Scene.read({"name":name,"captured_at":(captured+timedelta(minutes=index*3)).isoformat(),
            "orientation":"upright","light_mode":"transmitted" if is_stencil else "reflected",
            "instrument":"Synthetic repeatable inspection camera",
            "specimen_kind":"stencil" if is_stencil else "printed-board","specimen_part":"whole-specimen",
            "mm_per_pixel":.02,"notes":"Procedural inspection material, not a production board or calibration certificate."},synthetic=True)
        frames.append(Frame(coupon_image(index),original,record))
    return frames
