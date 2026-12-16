# A-Roll / 口播初剪 · Resolve internal menu entry
def launch_v3(host):
    import sys
    import runpy
    from pathlib import Path
    folder = Path.home() / 'Library/Application Support/ARollV3'
    if host is None:
        import DaVinciResolveScript as bmd
        host = bmd.scriptapp('Resolve')
    # Avoid leaving modules or search paths in Resolve's shared Python console.
    saved = {k:sys.modules.pop(k,None) for k in ('ar2types','ar2board','timeline3')}
    sys.path.insert(0,str(folder))
    try:
        runpy.run_path(str(folder / 'bridge.py'))['main'](host)
    finally:
        sys.path.remove(str(folder))
        for k,v in saved.items():
            sys.modules.pop(k,None)
            if v is not None:
                sys.modules[k]=v

launch_v3(globals().get('resolve'))
