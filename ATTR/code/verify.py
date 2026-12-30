import json
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np
from attributes import trace, demo, coherence, avo, attenuation

def verify():
    r = demo()
    assert abs(r["autocorrelation"][0]-1) < 1e-10
    assert abs(r["attenuation"]["q"]-80) < 1e-8
    assert abs(r["avo"]["gradient"]+.1) < 1e-10 and abs(r["avo"]["intercept"]-.2) < 1e-10
    assert np.allclose(r["coherence"][0,0,:270],1)
    assert r["coherence"][0,0,390] < .99
    assert np.argmax(abs(r["reflectivity"])) == 200
    assert np.isfinite(r["ar_residual"]).all() and r["ac_fwhm_s"] > 0
    assert np.isnan(r["instantaneous_hz"][0])
    t = np.arange(1000)/100
    x = 2*np.sin(2*np.pi*10*t)
    a = trace(x,100,picks={"P":200})
    assert np.isclose(a["amplitude"][100],2)
    assert np.isclose(np.median(a["instantaneous_hz"][50:-50]),10)
    assert np.isclose(a["snr"]["P"]["db"],0,atol=1e-8)
    assert np.isclose(np.sum(a["psd"])*np.diff(a["psd_frequency"])[0],2,rtol=.01)
    assert np.isclose(a["stft_frequency"][np.argmax(a["stft_abs"].mean(axis=1))],10,atol=.4)
    assert np.isnan(coherence(np.zeros((3,3,64)))).all()
    for fn, args in [(trace, (np.zeros(100),100)), (avo, ([1,2],[1,2])),
                     (attenuation, (np.arange(10),np.ones(10),np.ones(10),.5))]:
        try:
            fn(*args)
        except ValueError:
            continue
        raise AssertionError("无效输入未拒绝")
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        root = Path(tmp)
        data, index, out = root/"test.npz", root/"index.jsonl", root/"frame.npz"
        x = np.random.default_rng(42).normal(size=(3,3,6000))
        x[1,:,200:300] *= 20
        np.savez(data,x=x,arrivals=[[1200,2400],[200,-1],[-1,-1]],val=[False,True,True])
        def cli(*args):
            return subprocess.check_output([sys.executable,"-B",str(Path(__file__).with_name("attributes.py")),*args],encoding="utf-8")
        cli("scan","--data",data,"--out",index)
        rows = [json.loads(line) for line in index.read_text(encoding="utf-8").splitlines()]
        assert [row["row"] for row in rows] == [1,2] and rows[1]["kind"] == "unknown"
        assert not cli("search","--data",index,"--max-db","5")
        assert json.loads(cli("search","--data",index,"--max-db","40"))["row"] == 1
        cli("frame","--data",data,"--row","1","--start","100","--end","500","--out",out)
        with np.load(out,allow_pickle=False) as frame:
            assert frame["time"][0] == 1 and frame["time"][-1] == 4.99
    print("PASS: 11 methods, invalid inputs, scan, search, frame")
if __name__ == "__main__":
    verify()
