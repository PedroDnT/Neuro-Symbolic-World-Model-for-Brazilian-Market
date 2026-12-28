"""Build a portable, offline HTML file from a local simulation run."""
import json
from pathlib import Path


def build():
    root = Path(__file__).resolve().parent
    html = (root / "index.html").read_text(encoding="utf8")
    for key,file in [('STYLES','style.css'),('MATH','math.js'),('APP','app.js')]:
        html=html.replace('/*'+key+'*/',(root/file).read_text(encoding='utf8'))
    payload=(root.parent/'results/synthetic.json').read_text(encoding='utf8')
    assert set(json.loads(payload))=={'controle','transmissao','alerta'}
    html=html.replace('__DATA__',payload.replace('<',r'\u003c'))
    dest=root.parent/'dist'
    dest.mkdir(exist_ok=True)
    (dest/'index.html').write_text(html,encoding='utf8')
    print('HTML',len(html.encode()),'bytes')
if __name__=='__main__': build()
