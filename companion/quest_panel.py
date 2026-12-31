"""Find the default two-pane quest skin before OCR. No saved templates or pixels."""
from dataclasses import dataclass
from itertools import groupby
import re
from statistics import median

from dialogue import clean, speaker_name
import quest_index
import vision


@dataclass(frozen=True)
class Panel:
    body: tuple
    footer: tuple
    count: int
    covered: bool = False


def runs(line, minimum):
    import numpy as np
    ends = np.flatnonzero(np.diff(np.r_[False, line, False])).reshape(-1, 2)
    return [(int(a), int(b)) for a,b in ends if b-a >= minimum]


def locate(image):
    """Pair a blue cap with two vertical rails, inset column seam and blue footer."""
    import numpy as np
    w,h = image.size
    step = max(1, w//960)
    # Sample the blue channel first. Only inspect full resolution near a candidate.
    rgb = np.asarray(image)
    r,g,b = rgb[::step,::step,:3].transpose(2,0,1)
    blue = (b>78) & (r<b-40) & (g<b-35)
    minimum = max(95, int(.115*w/step))
    scan = np.flatnonzero(blue.sum(axis=1)>=minimum)
    for _,band in groupby(enumerate(scan),lambda v:v[1]-v[0]):
        ys = [int(y) for _,y in band]
        if len(ys)<2:
            continue
        top = ys[0]*step
        # Bridge thin gaps where the title glyphs cover the cap.
        row = blue[ys[:6]].any(axis=0)
        for a,b in runs(~row,1):
            if a and b<len(row) and b-a<max(4,len(row)*.012):
                row[a:b] = True
        cap = max(runs(row,minimum),key=lambda s:s[1]-s[0],default=None)
        if not cap:
            continue
        start,end = (x*step for x in cap)
        length = end-start
        mid = (start+end)//2
        if top+length*.29>=h:
            continue
        # Silver outer rails sit beyond the ends of the title, even after resizing.
        strip = rgb[top+int(length*.09):top+int(length*.29):3,:,1]
        rails = np.percentile(strip,20,axis=0)
        def edge(direction):
            for offset in range(int(.51*length),int(.94*length)):
                x = mid+offset*direction
                if not 0<=x<w:
                    break
                if rails[x]>83 and rails[x-6*direction]<45:
                    return x
        left,right = edge(-1),edge(1)
        if left is None or right is None:
            continue
        width = right-left
        center = (left+right)//2
        if width<250 or abs(center-mid)>.065*width:
            continue
        # Multiple adjacent bottom buttons or a single OK button.
        x0,x1 = int((center-.18*width)/step),int((center+.18*width)/step)
        y0 = (top+int(.23*width))//step
        bands = runs(blue[y0:,x0:x1].sum(axis=1)>.034*width/step,2)
        for low,high in bands:
            upper,lower = (low+y0)*step,(high+y0)*step
            if lower-upper>.065*width or lower>=h:
                continue
            buttons = runs(blue[low+y0:high+y0,x0:x1].any(axis=0),.012*width/step)
            if not buttons or len(buttons)>4:
                continue
            first,last = (x0+buttons[0][0])*step,(x0+buttons[-1][1])*step
            if abs((first+last)/2-center)>.075*width:
                continue
            # The horizontal pane border and divider survive changes of font size.
            interior = rgb[top:upper,left:right,1]
            if (interior[::4,::4]<66).mean()<.78:
                continue
            profile = np.median(interior[::3],axis=0)
            pairs = runs(profile>27,1)
            seams = [(a,b) for (_,a),(b,_) in zip(pairs,pairs[1:])
                     if .38*width<a<.77*width and .004*width<b-a<.038*width]
            if not seams:
                continue
            seam = min(seams,key=lambda s:abs(s[0]-.665*width))
            divider = left+seam[0]
            rows = np.percentile(interior[:int(width*.17),int(width*.025):seam[0]-6:3],20,axis=1)
            borders = runs(rows>27,1)
            header = [j for i,j in borders if .038*width<i<.14*width]
            if not header:
                continue
            body = (left+round(.018*width),top+header[0]+3,divider-5,upper-round(.016*width))
            if body[3]-body[1]<45:
                continue
            # A second blue title (e.g. Help) covers the quest. Fail closed.
            inside = blue[body[1]//step:body[3]//step,x0:x1]
            covered = last-first>.30*width or bool((inside.sum(axis=1)>.115*width/step).any())
            return Panel(body,(first,upper,last,lower),1 if last-first<.14*width else 2,covered)
    return None


def prepare(image,panel):
    """Boost neutral lettering. Exclude whole colored instruction rows including halos."""
    import numpy as np
    from PIL import Image
    rgb = np.asarray(image.crop(panel.body))[:,:,:3].astype('int16')
    r,g,b = rgb.transpose(2,0,1)
    low,high = np.minimum(np.minimum(r,g),b),np.maximum(np.maximum(r,g),b)
    color = ((high-low>65)&(high>105)).sum(axis=1)
    mask = color>max(6,rgb.shape[1]*.012)
    mask = np.convolve(mask.astype(int),[1]*5,mode='same')>0
    ink = np.clip((low-42)*2,0,255)
    ink[mask,:] = 0
    ink[high-low>58] = 0
    out = Image.fromarray((255-ink).astype('uint8'))
    scale = min(2,2600/max(out.size))
    if scale>1:
        out = out.resize(tuple(round(n*scale) for n in out.size))
    return out.convert('RGBA')


def unsafe(text):
    return (vision.PRIVATE.search(text) or vision.BLOCK.search(re.sub(
                r"\b(your|our|the|my|their) (equipment|inventory)\b",r"\1 gear",text,flags=re.I))
            or any(vision.CHAT.search(s.strip()) and not re.match(r"^wanted\s*:",s.strip(),re.I)
                   for s in text.splitlines())
            or re.search(r'\b(?:knowledgebase|contact support|my tickets|report a bug)\b',text,re.I))


def extract(boxes, size, panel, page_size, reference=None, target='', lookup=None):
    """OCR coordinates refer to the isolated, enlarged body. Layouts refer to the game."""
    lines = vision.rows(boxes)
    if not lines:
        return None,'No text inside the frame'
    if unsafe('\n'.join(a.text for a in lines)):
        return None,'Blocked private text, chat or overlay'
    body = []
    for a in lines:
        s = a.text.strip()
        if re.match(r'^(?:this is a repeatable|completing this quest will|you have (?:never|previously) completed|next objective|quest level|quest rewards?)\b',s,re.I):
            break
        if re.search(r'[^\W\d_]',s):
            body.append(a)
    text = clean('\n'.join(a.text for a in body))
    text = re.sub(r'(?<=\w)- (?=[a-z])','-',text)
    text = re.sub(r"(?<!\S)\|(?=\s+[a-z])","I",text)
    if not text or len(text)>3000 or not re.search(r'[a-zA-Z]{2}',text):
        return None,'No readable dialogue'
    fixed,npc = (lookup or quest_index.match)(reference,text) if reference else (text,'')
    npc = speaker_name(npc)
    l,t,r,b = panel.body
    sx,sy = (r-l)/page_size[0],(b-t)/page_size[1]
    w,h = size
    def rect(x,y,u,v):
        return [round(1000*q/d) for q,d in zip((x,y,u,v),(w,h,w,h))]
    layout = dict(rows=[rect(l+a.x*sx,t+a.y*sy,l+a.r*sx,t+a.b*sy) for a in body[:36]],
                  marks=[rect(*panel.footer)],cues=[1,0,1,int(panel.count>1),0],
                  veto=0,scale=max(1,round(1000*sy*median(a.b-a.y for a in body)/h)),
                  aspect=round(100*w/h))
    confident = npc or len(text.split())>=3 or re.search(r'[.!?]',text)
    return vision.Scene(fixed,npc or speaker_name(target),'quest' if confident else 'uncertain',
                        layout,'reference' if npc else 'controls'), ('Single button' if panel.count==1 else 'Quest buttons')
