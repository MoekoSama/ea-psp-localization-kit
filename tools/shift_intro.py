"""Re-encode only the Shift tour introduction, retaining its ATRAC3+ frames."""
import subprocess
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from offline_build import OUT, PUHUI, WORK, ROOT, PREFIX, ext, sc

BASE = WORK/'bug_review'
BIN = Path('E:/Codex/2026-09-14/ni-h/work/pmfa_bin')
FF = Path('E:/汉化工程/_shared_ffmpeg/ffmpeg.exe')
CUES = [
    (0.18,1.80,'欢迎来到世界巡回赛！'),
    (1.80,4.62,'全球顶尖的街头车手齐聚于此，一决高下。'),
    (5.12,8.25,'想闯出名堂，就在这里证明自己吧。'),
    (8.90,11.10,'想留在赛场上，就得赢得比赛。'),
    (11.10,13.85,'赢得越多，能参加的赛事就越多。'),
    (14.28,16.90,'首先，你得拿到新手驾照。'),
    (17.20,20.85,'想一路闯到巡回赛终点，还得再考五张驾照。'),
    (21.54,25.93,'世界各地的车手都想跻身十大车王之列。'),
    (26.31,29.55,'位居榜首的是渡边亮。'),
    (30.00,33.46,'他在所有比赛项目中都保持着不败纪录。'),
    (34.00,37.10,'要想挑战他，你得先击败其他车王。'),
    (37.50,39.63,'赢下比赛，称霸各项赛事，'),
    (39.63,42.81,'下一位车王就会邀请你一决高下。'),
    (43.22,46.72,'赢下所有对决，你就能挑战渡边亮。'),
]


def stamp(t):
    s, ms = divmod(round(t*1000), 1000)
    return f'00:00:{s:02},{ms:03}'


def run(*args):
    with (BASE/'encoding.log').open('ab') as log:
        subprocess.run(args, cwd=BASE, stdout=log, stderr=log, check=True)


def encode():
    BASE.mkdir(exist_ok=True)
    (BASE/'demux').mkdir(exist_ok=True)
    iso = next(ROOT.glob('*Shift*.iso'))
    _, fm = ext.read_iso_index(iso)
    with iso.open('rb') as f:
        x,y = [fm[PREFIX+k][1]*2048 for k in ('data.fxp','data1.fxp')]
        entry = sc.parse_fxp_index(f,x)['by_lower']['ovid/intro.pmf']
        (BASE/'intro.pmf').write_bytes(sc.read_fxp_member(f,x,y,entry))
    subprocess.run([BIN/'pmfdemux.exe','intro.pmf','demux'],cwd=BASE,capture_output=True)
    run(BIN/'at3tool.exe','-d','demux/intro.pmf.at3','demux/game.wav')
    font = ImageFont.truetype(str(PUHUI), 17)
    dest = OUT/'Subtitles/shift'
    dest.mkdir(parents=True, exist_ok=True)
    (dest/'intro.srt').write_text('\n'.join(
        f'{i}\n{stamp(a)} --> {stamp(b)}\n{s}\n' for i,(a,b,s) in enumerate(CUES,1)),encoding='utf8')
    with subprocess.Popen([FF,'-v','error','-i','intro.pmf','-an','-pix_fmt','rgb24','-f','rawvideo','-'],
                          stdout=subprocess.PIPE,cwd=BASE) as decoder, subprocess.Popen(
            [FF,'-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','480x272','-r','30000/1001','-i','-',
             '-c:v','rawvideo','-pix_fmt','yuyv422','-y','sub.avi'], stdin=subprocess.PIPE,cwd=BASE) as encoder:
        i = 0
        while pixels := decoder.stdout.read(480*272*3):
            im = Image.frombytes('RGB',(480,272),pixels)
            for a,b,line in CUES:
                if a <= i*1001/30000 < b:
                    assert font.getlength(line) < 448
                    ImageDraw.Draw(im).text((240,231),line,font=font,anchor='mm',fill='white',
                                            stroke_width=2,stroke_fill='black')
            encoder.stdin.write(im.tobytes())
            i += 1
        encoder.stdin.close()
        assert decoder.wait()==encoder.wait()==0 and i==1567
    run(BIN/'psmfenc.exe','-audio','-avgb','128','-adjust_v','sub.avi','demux/game.wav','original.atx')
    atx = bytearray((BASE/'original.atx').read_bytes())
    original = (BASE/'demux/intro.pmf.at3').read_bytes()[80:]
    assert len(atx)-80 == 1128*752 and len(original)==1128*744
    for i in range(1128):
        off = 80+i*752
        assert atx[off:off+4] == bytes.fromhex('0fd0285c')
        atx[off+8:off+752] = original[i*744:(i+1)*744]
    (BASE/'original.atx').write_bytes(atx)
    run(BIN/'psmfenc.exe','-video','-avgb','1750','-peakb','2000','sub.avi','caption.bsf')
    # This legacy muxer can fail in Mark.xml export after flushing MPS and IMF.
    # Validate both indices and independently decode the result before use.
    proc = subprocess.run([BIN/'psmfmux.exe','caption.bsf','original.atx','tour.mps'],cwd=BASE,
                          capture_output=True)
    if proc.returncode not in (0,3221225477):
        proc.check_returncode()
    compose(BASE, 'tour.mps')


def compose(folder, filename):
    src = (BASE/'intro.pmf').read_bytes()
    stream = (folder/filename).read_bytes()
    assert len(stream)%2048==0 and len(stream)+2048 <= len(src)
    assert all(stream[i:i+4]==b'\0\0\1\xba' for i in range(0,len(stream),2048))
    header = bytearray(src[:2048])
    xui = (folder/'IMF/XUI/E000.xui').read_bytes()[12:]
    rpi = (folder/'IMF/RPI/BFE0.rpi').read_bytes()[10:]
    assert len(xui)==1568*24 and xui[-24:-22]==b'\0\xff'
    frames = [xui[i:i+24] for i in range(0,len(xui)-24,24)]
    assert [int.from_bytes(a[12:18],'big') for a in frames]==[90000+i*3003 for i in range(1567)]
    keys = [a for a in frames if a[1]==1]
    assert len(rpi)==16*(len(keys)+1) and rpi[-16:-14]==b'\0\xff'
    header[0x82:0x86] = (folder/'IMF/es.lst').read_bytes()[2:6]
    struct.pack_into('>I',header,12,len(stream))
    struct.pack_into('>I',header,0x8a,len(keys))
    header[0xa2:] = bytes(2048-0xa2)
    for i,key in enumerate(keys):
        pts = int.from_bytes(key[12:18],'big')
        sector = int.from_bytes(key[20:],'big')
        ri = rpi[16*i:16*i+16]
        assert sector==int.from_bytes(ri[12:],'big') and sector*2048<len(stream)
        struct.pack_into('>HII',header,0xa2+i*10,0xc000+2*int.from_bytes(ri[10:12],'big'),pts,sector)
    (BASE/'tour.pmf').write_bytes(header+stream)
    subprocess.run([BIN/'pmfdemux.exe','tour.pmf','demux'],cwd=BASE,capture_output=True)
    assert (BASE/'demux/tour.pmf.at3').read_bytes()==(BASE/'demux/intro.pmf.at3').read_bytes()
    run(FF,'-v','error','-xerror','-i','tour.pmf','-f','null','-')
    print(len(stream)+2048, len(keys))


if __name__=='__main__':
    encode()
