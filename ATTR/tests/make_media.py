# -*- coding: utf-8 -*-
"""缩放截图、合成 11 方法总览、生成动态 GIF。"""
import glob
import os
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(r'F:\dsh-lab\workspace\outputs\seismic-transfer\ATTR')
RAW = ROOT / 'shots' / '_raw'
SHOTS = ROOT / 'shots'
GIFD = ROOT / 'shots' / '_gif'

targets = {
    'attr_14_1280.png': (1280, 720), 'attr_15_1280_drawer.png': (1280, 720),
    'attr_16_1920.png': (1920, 1080),
}
made = []
for f in sorted(RAW.glob('attr_*.png')):
    im = Image.open(f)
    tgt = targets.get(f.name, (1440, 900))
    if im.size != tgt:
        im = im.resize(tgt, Image.LANCZOS)
    out = SHOTS / f.name
    im.save(out, optimize=True)
    made.append((f.name, tgt))
print('scaled', len(made))

# 11 方法总览（3×4，含反褶积第 12 格）
tiles = [
    ('01 Autocorr (real)', 'attr_m_01_autocorr_real_1440.png'),
    ('02 Spectrum (real)', 'attr_m_02_spectrum_real_1440.png'),
    ('03 Amplitude (real)', 'attr_m_03_amplitude_real_1440.png'),
    ('04 Complex (real)', 'attr_m_04_complex_real_1440.png'),
    ('05 SNR (real)', 'attr_m_05_snr_real_1440.png'),
    ('06 Resolution (real)', 'attr_m_06_resolution_real_1440.png'),
    ('07 AR (real)', 'attr_m_07_ar_real_1440.png'),
    ('08 Attenuation (synthetic)', 'attr_m_08_attenuation_synth_1440.png'),
    ('09 Coherence (synthetic)', 'attr_m_09_coherence_synth_1440.png'),
    ('10 AVO (synthetic)', 'attr_m_10_avo_synth_1440.png'),
    ('11 STFT (real)', 'attr_m_11_transform_real_1440.png'),
    ('11 Deconv (synthetic)', 'attr_m_11_transform_deconv_synth_1440.png'),
]
tw, th = 480, 300
cols, rows = 3, 4
pad, top = 10, 22
W = cols * tw + (cols + 1) * pad
H = rows * (th + top) + (rows + 1) * pad
canvas = Image.new('RGB', (W, H), (244, 247, 250))
dr = ImageDraw.Draw(canvas)
for i, (label, name) in enumerate(tiles):
    p = SHOTS / name
    if not p.exists():
        print('missing', name); continue
    im = Image.open(p).convert('RGB').resize((tw, th), Image.LANCZOS)
    x = pad + (i % cols) * (tw + pad); y = pad + (i // cols) * (th + top + pad)
    canvas.paste(im, (x, y + top))
    dr.rectangle([x, y + top, x + tw - 1, y + top + th - 1], outline=(206, 216, 228))
    dr.text((x + 4, y + 4), label, fill=(23, 40, 59))
canvas.save(SHOTS / 'overview_11_methods.png', optimize=True)
print('overview', canvas.size)

# GIF：播放（复地震道，参考帧锁定）+ 参数变化
frames = sorted(GIFD.glob('g*.png'))
imgs = []
for f in frames:
    im = Image.open(f).convert('RGB')
    im = im.crop((240, 60, 1574, 962)).resize((1000, 676), Image.LANCZOS)
    imgs.append(im.quantize(colors=128, method=Image.MEDIANCUT).convert('P'))
if imgs:
    durs = [1100] + [520] * (len(imgs) - 3) + [900, 1400]
    durs = durs[:len(imgs)]
    while len(durs) < len(imgs):
        durs.append(600)
    imgs[0].save(SHOTS / 'demo_playback_param.gif', save_all=True, append_images=imgs[1:], duration=durs, loop=0, optimize=True)
    print('gif frames', len(imgs), 'bytes', (SHOTS / 'demo_playback_param.gif').stat().st_size)
