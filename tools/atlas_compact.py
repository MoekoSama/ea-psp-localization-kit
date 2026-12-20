import font_codec as fc

def crop(f,r):
    x,y=r['x'],r['y']
    return f['atlas'][y:y+r['h'],x:x+r['w']]

def compact(raw):
    f=fc.parse_fntm_full(raw)
    w=f['tex_w']
    if not any(0x4e00<=r['ch']<=0x9fff for r in f['recs']):
        return raw
    shelves=[]
    bottom=1
    tiles={}
    glyphs=[]
    for r in sorted(f['recs'],key=lambda r:(-r['h'],-r['w'],r['ch'])):
        a,b=r['w'],r['h']
        bits=crop(f,r)
        key=a,b,bits.tobytes()
        if not a*b:
            x=y=0
        elif key in tiles:
            x,y=tiles[key]
        else:
            s=max((s for s in shelves if s[0]+a<w),default=None)
            if s is None:
                s=[1,bottom]
                shelves.append(s)
                bottom+=b+1
            x,y=tiles[key]=tuple(s)
            s[0]+=a+1
        glyphs.append(dict(r,x=x,y=y,bits=bits))
    h=bottom+bottom%2
    if h>=f['tex_h']: return raw
    bg=int(f['atlas'][0,0])
    if f['pal'][bg][-1]: return raw
    data=fc.build_fntm_full(dict(f,kerning=f['kerning'].rsplit(b'Buy ERTS',1)[0]),glyphs,w,h,f['pal'],bg)
    g=fc.parse_fntm_full(data)
    for k in ('count','pal','kerning','line_h','stride','sub0','tex_w'):
        assert f[k]==g[k],k
    for r,t in zip(f['recs'],g['recs']):
        assert dict(r,x=t['x'],y=t['y'])==t
        assert crop(f,r).tobytes()==crop(g,t).tobytes()
    return data if len(data)<len(raw) else raw

