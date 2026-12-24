"""Local research-session store and interoperable network export utilities."""
from __future__ import annotations
import json, sqlite3, hashlib, html
from pathlib import Path
from datetime import datetime, timezone

def _json(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,default=str)
class ResearchWorkspace:
    def __init__(self,path='biointel_research_workspace.sqlite'):
        self.path=str(path); Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(self.path) as c:
            c.execute('''CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, name TEXT, kind TEXT, payload TEXT, sha256 TEXT, created_utc TEXT, source_manifest TEXT)''')
    def save(self,name,kind,payload,source_manifest=None):
        body=_json(payload); digest=hashlib.sha256(body.encode()).hexdigest()
        with sqlite3.connect(self.path) as c:
            cur=c.execute('INSERT INTO sessions(name,kind,payload,sha256,created_utc,source_manifest) VALUES(?,?,?,?,?,?)',(name,kind,body,digest,datetime.now(timezone.utc).isoformat(),_json(source_manifest or [])))
            return {'id':cur.lastrowid,'sha256':digest,'database':self.path}
    def list(self):
        with sqlite3.connect(self.path) as c:
            c.row_factory=sqlite3.Row
            return [dict(r) for r in c.execute('SELECT id,name,kind,sha256,created_utc FROM sessions ORDER BY id DESC')]
    def load(self,session_id):
        with sqlite3.connect(self.path) as c:
            c.row_factory=sqlite3.Row; r=c.execute('SELECT * FROM sessions WHERE id=?',(int(session_id),)).fetchone()
        if not r: raise KeyError(session_id)
        payload=json.loads(r['payload']); actual=hashlib.sha256(_json(payload).encode()).hexdigest()
        if actual!=r['sha256']: raise ValueError('Session checksum mismatch')
        return {'metadata':dict(r),'payload':payload,'verified':True}

def export_graphml(graph:dict,path):
    nodes=graph.get('nodes',{}); edges=graph.get('edges',[])
    if isinstance(nodes, list): nodes={str(n.get('id',i)):n for i,n in enumerate(nodes)}
    lines=['<?xml version="1.0" encoding="UTF-8"?>','<graphml xmlns="http://graphml.graphdrawing.org/xmlns">','<graph id="BIOINTELLIGENCE" edgedefault="directed">']
    for k,v in nodes.items(): lines.append(f'<node id="{html.escape(str(k),quote=True)}"><data key="label">{html.escape(str(v.get("label",k)))}</data><data key="kind">{html.escape(str(v.get("kind","unknown")))}</data></node>')
    for i,e in enumerate(edges): lines.append(f'<edge id="e{i}" source="{html.escape(str(e["source"]),quote=True)}" target="{html.escape(str(e["target"]),quote=True)}"><data key="kind">{html.escape(str(e.get("kind","association")))}</data><data key="evidence">{html.escape(str(e.get("evidence_type","unspecified")))}</data></edge>')
    lines+=['</graph>','</graphml>']; Path(path).write_text('\n'.join(lines),encoding='utf-8'); return str(Path(path).resolve())

def render_interactive_html(graph:dict,path,title='BIOINTELLIGENCE molecular network'):
    raw_nodes=graph.get('nodes',{}); nodes=list(raw_nodes.values()) if isinstance(raw_nodes,dict) else list(raw_nodes); edges=graph.get('edges',[])
    data={'nodes':nodes,'edges':edges}
    # Self-contained SVG network viewer: draggable nodes, zoom, selection and details.
    payload=json.dumps(data).replace('</','<\\/')
    doc='''<!doctype html><html><head><meta charset="utf-8"><title>'''+html.escape(title)+'''</title><style>body{margin:0;font:14px Segoe UI,Arial;background:#071827;color:#eaf5ff}header{padding:14px 20px;background:#102b40}main{display:grid;grid-template-columns:1fr 300px;height:calc(100vh - 55px)}svg{width:100%;height:100%;background:radial-gradient(#193c54,#071827)}aside{padding:18px;background:#10283a;overflow:auto}line{stroke:#6f9bb5;stroke-width:2}circle{stroke:#c8f4ff;stroke-width:2;cursor:grab}text{fill:#f4fbff;font-size:12px;pointer-events:none}.node{cursor:pointer}.muted{color:#a8c2d4}</style></head><body><header><b>'''+html.escape(title)+'''</b> <span class="muted"> • drag nodes • click for evidence • scroll to zoom</span></header><main><svg id="view" viewBox="0 0 1100 760"></svg><aside><h3 id="name">Select a molecule</h3><div id="detail" class="muted">Node and edge metadata will appear here. Database associations are not automatically causal.</div><hr><h4>Evidence limitations</h4><p class="muted">This visualization displays supplied network records. It does not prove that an interaction occurs in a particular cell culture.</p></aside></main><script>const D='''+payload+''';const S=document.getElementById('view'),N=D.nodes.map((n,i)=>({...n,x:100+(i%6)*175,y:100+Math.floor(i/6)*135})),by=Object.fromEntries(N.map(n=>[n.id,n]));const E=D.edges.filter(e=>by[e.source]&&by[e.target]);let scale=1;function draw(){S.innerHTML='';E.forEach(e=>{let a=by[e.source],b=by[e.target],l=document.createElementNS('http://www.w3.org/2000/svg','line');l.setAttribute('x1',a.x);l.setAttribute('y1',a.y);l.setAttribute('x2',b.x);l.setAttribute('y2',b.y);S.append(l)});N.forEach(n=>{let g=document.createElementNS('http://www.w3.org/2000/svg','g');g.setAttribute('class','node');let c=document.createElementNS('http://www.w3.org/2000/svg','circle');c.setAttribute('cx',n.x);c.setAttribute('cy',n.y);c.setAttribute('r',n.kind==='cell_model'?34:25);c.setAttribute('fill',n.kind==='stimulus'?'#bd7542':n.kind==='cell_model'?'#287b8e':'#315e9a');let t=document.createElementNS('http://www.w3.org/2000/svg','text');t.setAttribute('x',n.x);t.setAttribute('y',n.y+43);t.setAttribute('text-anchor','middle');t.textContent=n.label||n.id;g.append(c,t);g.addEventListener('click',()=>{document.getElementById('name').textContent=n.label||n.id;document.getElementById('detail').textContent=JSON.stringify(n,null,2)+'\\n\\nConnected edges: '+E.filter(e=>e.source===n.id||e.target===n.id).map(e=>JSON.stringify(e)).join(' | ')});let drag=false;g.addEventListener('pointerdown',ev=>{drag=true;g.setPointerCapture(ev.pointerId)});g.addEventListener('pointerup',()=>drag=false);g.addEventListener('pointermove',ev=>{if(!drag)return;let p=S.createSVGPoint();p.x=ev.clientX;p.y=ev.clientY;p=p.matrixTransform(S.getScreenCTM().inverse());n.x=p.x;n.y=p.y;draw()});S.append(g)})}S.addEventListener('wheel',e=>{e.preventDefault();scale*=e.deltaY<0?1.08:.92;S.setAttribute('viewBox',`0 0 ${1100/scale} ${760/scale}`)},{passive:false});draw();</script></body></html>'''
    Path(path).write_text(doc,encoding='utf-8'); return str(Path(path).resolve())
