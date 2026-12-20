import json,shutil
from nfs6_memory import out, sources, read, collect_iso_files, entries, ext, digest
import offline_verify as ov,screen_verify as sv
shutil.copytree(ov.OUT/'Subtitles'/'shift',out/'Subtitles'/'shift',dirs_exist_ok=True)
ov.OUT=sv.OUT=out
results=json.loads((out/'memory.json').read_text())
for p in sources:
    dst=out/p.name
    game=p.stem[:-4]
    sha=ov.verify(game)['sha256'] if game in (*ov.POOLS,'shift') else digest(dst)
    assert sha==results[p.name]['sha256']
    with dst.open('rb') as f:
        _,fm=collect_iso_files(f)
        for key in fm:
            if not key.endswith('bundle.viv'): continue
            raw=ext.unwrap_ea(read(f,fm[key]))[0]
            if raw[:4]!=b'BIGF': continue
            for name,blob in entries(raw)[0]:
                path='psp_game/usrdir/'+name.lower().replace(chr(92),'/')
                if path in results[p.name]['savings']:
                    assert blob==read(f,fm[path]),path
    print(game,'ok',flush=True)
sv.verify()
