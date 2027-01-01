"""Global shortcuts: names, defaults and Windows registration."""

# The order is stored in settings, so positions 3 and 4 keep their place.
ACTIONS = ('This is dialogue','Ignore this window','Listening on or off','Replay the last line',
           'Pause or resume speech','Read the screen now','Show this window','Stop speaking')
MODS = {'Ctrl+Shift':6, 'Ctrl+Alt':3, 'Alt+Shift':5, 'Ctrl+Alt+Shift':7}
KEYS = {**{f'F{i}':111+i for i in range(1,12)},
        **{chr(i):i for i in range(65,91)}}
OPTIONS = ['Off']+[f'{m}+{k}' for m in MODS for k in KEYS]
DEFAULT = ['Ctrl+Shift+F3','Ctrl+Shift+F4','Ctrl+Shift+F5','Ctrl+Shift+F6',
           'Ctrl+Alt+Shift+D','Ctrl+Alt+Shift+R','Ctrl+Shift+F9','Ctrl+Shift+F10']


def valid(keys):
    if not isinstance(keys,list) or len(keys)!=len(ACTIONS) or not all(k in OPTIONS for k in keys):
        return False
    enabled = [k for k in keys if k!='Off']
    return len(enabled)==len(set(enabled))


def register(user, keys, previous):
    for action in previous:
        user.UnregisterHotKey(None,action)
    registered,failed = {},[]
    for action,key in enumerate(keys,114):
        if key=='Off':
            continue
        mods,letter = key.rsplit('+',1)
        pair = MODS[mods],KEYS[letter]
        if user.RegisterHotKey(None,action,0x4000|pair[0],pair[1]):
            registered[action] = pair
        else:
            failed.append(key)
    return registered,failed


def rectangle(start,end,size,client,name=False):
    def points(a,b,limit):
        return sorted(max(0,min(v/limit,1)) for v in (a,b))
    l,r = points(start[0],end[0],size[0])
    t,b = points(start[1],end[1],size[1])
    if (r-l)*client[0] < (25 if name else 90) or (b-t)*client[1] < (10 if name else 30):
        return None
    return [l,t,r,b]
