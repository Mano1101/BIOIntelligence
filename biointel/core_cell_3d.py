"""The cell as a 3D scene, built from the same atlas and working offline.

The scene this replaces loaded Three.js from a content delivery network, so
it rendered nothing on a machine without internet — in an application whose
premise is offline operation. Three.js ships inside this build instead
(MIT licence, the licence file is next to it in assets/vendor), and the
page references it by a local path. Nothing is fetched.

Geometry comes from `core_cell_atlas`, the same description the 2D view
draws, so the two cannot drift apart. The third dimension is the `z` on
each shape; a shape that does not set one sits in the mid-plane.

Clicks are reported back to the host application through the document
title. That looks like a trick and it is the robust choice here: a
QWebChannel needs a transport object injected before the page's scripts
run, and a page that loads from a file URL in a frozen build is exactly
where that setup tends to fail silently. A title change is delivered by Qt
as a plain signal and works the same in a browser, where the title simply
shows the selection.
"""
from __future__ import annotations

import json
import os

from . import core_cell_atlas as atlas
from .widgets import resource_path

VENDOR_THREE = ("assets", "vendor", "three.min.js")


def three_js_path() -> str:
    """Where the bundled Three.js lives, resolved for source and frozen builds."""
    return resource_path(*VENDOR_THREE)


def three_js_available() -> bool:
    try:
        return os.path.getsize(three_js_path()) > 100_000
    except OSError:
        return False


def scene(morphology: str = "generic", dark: bool = True) -> dict:
    """The atlas turned into positioned ellipsoids.

    Scene units are the atlas's own 1000x700 box, recentred on the origin
    and scaled down, so a reader comparing the 3D view with the 2D one sees
    the same arrangement.
    """
    shape_set = atlas.get_morphology(morphology)
    palette = atlas.DARK_PALETTE if dark else atlas.PALETTE
    #: Compartments drawn as a transparent shell rather than a solid body.
    shells = {"plasma_membrane", "cytoplasm", "ecm", "nuclear_envelope"}
    bodies = []
    for index, shape in enumerate(shape_set.shapes):
        if shape.kind == "line":
            continue
        fill, stroke = palette.get(shape.compartment, ("#888888", "#444444"))
        colour = stroke if fill == "none" else fill
        rz = shape.rz or min(shape.rx, shape.ry) or 8.0
        bodies.append({
            "id": f"{shape.compartment}-{index}",
            "compartment": shape.compartment,
            "label": atlas.COMPARTMENTS[shape.compartment].name
            if shape.compartment in atlas.COMPARTMENTS else shape.compartment,
            "x": round((shape.x - 500) / 100.0, 3),
            "y": round((350 - shape.y) / 100.0, 3),
            "z": round(shape.z / 100.0, 3),
            "rx": round(max(shape.rx, 4) / 100.0, 3),
            "ry": round(max(shape.ry, 4) / 100.0, 3),
            "rz": round(max(rz, 4) / 100.0, 3),
            "rotation": shape.rotation,
            "colour": colour,
            "shell": shape.compartment in shells,
            "lobed": shape.kind == "blob",
        })
    fibres = []
    for shape in shape_set.shapes:
        if shape.kind == "line" and shape.points:
            (x1, y1), (x2, y2) = shape.points[0], shape.points[-1]
            fibres.append({
                "compartment": shape.compartment,
                "label": atlas.COMPARTMENTS[shape.compartment].name
                if shape.compartment in atlas.COMPARTMENTS else shape.compartment,
                "a": [round((x1 - 500) / 100, 3), round((350 - y1) / 100, 3),
                      round(shape.z / 100, 3)],
                "b": [round((x2 - 500) / 100, 3), round((350 - y2) / 100, 3),
                      round(shape.z / 100, 3)],
                "colour": palette.get(shape.compartment, ("#888", "#555"))[1],
            })
    return {"name": shape_set.name, "description": shape_set.description,
            "note": shape_set.note or atlas.GEOMETRY_NOTE,
            "bodies": bodies, "fibres": fibres, "dark": bool(dark)}


_PAGE = """<!doctype html>
<html><head><meta charset="utf-8">
<title>__TITLE__</title>
<style>
 html,body{margin:0;height:100%;overflow:hidden;background:__BG__;
   color:__FG__;font:13px system-ui,Segoe UI,Arial,sans-serif}
 #hud{position:absolute;left:12px;top:10px;background:__HUD__;
   padding:9px 12px;border-radius:9px;max-width:360px;line-height:1.45}
 #hud b{font-size:14px}
 #hint{position:absolute;right:12px;bottom:10px;background:__HUD__;
   padding:6px 10px;border-radius:8px;opacity:.85}
 #fallback{padding:26px;max-width:620px;line-height:1.6}
 canvas{display:block}
</style></head><body>
<div id="fallback" hidden>
 <h3>The 3D view could not start</h3>
 <p id="why"></p>
 <p>The 2D cell on the other tab shows the same compartments and needs
    no 3D support.</p>
</div>
<div id="hud"><b id="sel">__NAME__</b><div id="sub">__SUB__</div></div>
<div id="hint">Drag to rotate &middot; scroll to zoom &middot; click a compartment</div>
<script src="__THREE__"></script>
<script>
const DATA = __DATA__;
function fail(why){
  document.getElementById('fallback').hidden = false;
  document.getElementById('why').textContent = why;
  document.getElementById('hud').style.display = 'none';
  document.getElementById('hint').style.display = 'none';
  document.title = 'BIOINTEL3D:ERROR:' + why;
}
if (!window.THREE) {
  fail('Three.js did not load from the copy inside this installation.');
} else {
 try {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 200);
  camera.position.set(0, 2.2, 13);
  const renderer = new THREE.WebGLRenderer({antialias:true, alpha:true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  document.body.appendChild(renderer.domElement);
  scene.add(new THREE.AmbientLight(0xffffff, 1.15));
  const key = new THREE.DirectionalLight(0xffffff, 1.4);
  key.position.set(5, 7, 9); scene.add(key);
  const rim = new THREE.DirectionalLight(0x88bbff, 0.5);
  rim.position.set(-6, -3, -7); scene.add(rim);

  const root = new THREE.Group(); scene.add(root);
  const pickable = [];
  const unit = new THREE.SphereGeometry(1, 36, 26);

  DATA.bodies.forEach(function(b){
    const material = new THREE.MeshPhongMaterial({
      color: new THREE.Color(b.colour), shininess: b.shell ? 10 : 60,
      transparent: true, opacity: b.shell ? 0.13 : 0.95,
      side: b.shell ? THREE.DoubleSide : THREE.FrontSide,
      depthWrite: !b.shell});
    const lobes = b.lobed ? 4 : 1;
    for (let i = 0; i < lobes; i++) {
      const mesh = new THREE.Mesh(unit, material);
      const spread = b.lobed ? (i - (lobes - 1) / 2) * b.ry * 0.5 : 0;
      mesh.position.set(b.x, b.y + spread, b.z);
      const squash = b.lobed ? 0.26 : 1;
      mesh.scale.set(b.rx * (b.lobed ? 1 - Math.abs(i - 1.5) * 0.12 : 1),
                     b.ry * squash, b.rz * (b.lobed ? 0.7 : 1));
      if (b.rotation) mesh.rotation.z = -b.rotation * Math.PI / 180;
      mesh.userData = {label: b.label, compartment: b.compartment};
      root.add(mesh);
      if (!b.shell || b.compartment === 'plasma_membrane') pickable.push(mesh);
    }
  });

  DATA.fibres.forEach(function(f){
    const geometry = new THREE.BufferGeometry().setFromPoints(
      [new THREE.Vector3(f.a[0], f.a[1], f.a[2]),
       new THREE.Vector3(f.b[0], f.b[1], f.b[2])]);
    const line = new THREE.Line(geometry, new THREE.LineBasicMaterial(
      {color: new THREE.Color(f.colour), transparent: true, opacity: 0.55}));
    line.userData = {label: f.label, compartment: f.compartment};
    root.add(line);
  });

  function resize(){
    const w = window.innerWidth, h = window.innerHeight;
    camera.aspect = w / h; camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }
  window.addEventListener('resize', resize); resize();

  let dragging = false, last = [0, 0], spin = true;
  renderer.domElement.addEventListener('pointerdown', function(e){
    dragging = true; spin = false; last = [e.clientX, e.clientY];
  });
  window.addEventListener('pointerup', function(){ dragging = false; });
  window.addEventListener('pointermove', function(e){
    if (!dragging) return;
    root.rotation.y += (e.clientX - last[0]) * 0.007;
    root.rotation.x += (e.clientY - last[1]) * 0.007;
    last = [e.clientX, e.clientY];
  });
  renderer.domElement.addEventListener('wheel', function(e){
    camera.position.z = Math.max(5, Math.min(28,
      camera.position.z + e.deltaY * 0.01));
    e.preventDefault();
  }, {passive: false});

  const ray = new THREE.Raycaster(), pointer = new THREE.Vector2();
  renderer.domElement.addEventListener('click', function(e){
    pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
    pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
    ray.setFromCamera(pointer, camera);
    const hit = ray.intersectObjects(pickable, false)[0];
    if (!hit) return;
    const data = hit.object.userData;
    document.getElementById('sel').textContent = data.label;
    document.getElementById('sub').textContent = DATA.note;
    /* The host listens for the title changing. See this module's docstring
       for why that is used instead of a QWebChannel. */
    document.title = 'BIOINTEL3D:' + data.compartment;
  });

  (function animate(){
    requestAnimationFrame(animate);
    if (spin) root.rotation.y += 0.0016;
    renderer.render(scene, camera);
  })();
 } catch (err) {
  fail('The 3D view failed to start: ' + err.message);
 }
}
</script></body></html>
"""


def render_html(morphology: str = "generic", dark: bool = True,
                three_url: str = "") -> str:
    """The complete page. `three_url` defaults to the bundled copy."""
    data = scene(morphology, dark)
    url = three_url or _file_url(three_js_path())
    background = "#07192b" if dark else "#f4f9fc"
    foreground = "#e6f3fa" if dark else "#12232e"
    hud = "#102b40cc" if dark else "#ffffffd9"
    page = (_PAGE
            .replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
            .replace("__THREE__", url)
            .replace("__TITLE__", "BIOINTELLIGENCE 3D cell")
            .replace("__NAME__", data["name"])
            .replace("__SUB__", "Click a compartment")
            .replace("__BG__", background)
            .replace("__FG__", foreground)
            .replace("__HUD__", hud))
    return page


def _file_url(path: str) -> str:
    from pathlib import Path
    return Path(path).resolve().as_uri()


def write_html(output: str, morphology: str = "generic",
               dark: bool = True, standalone: bool = False) -> str:
    """Write the page to disk.

    With `standalone`, the Three.js source is inlined so the single file can
    be sent to someone else and still open. Otherwise it references the
    copy inside the installation, which keeps the file small.
    """
    if standalone:
        with open(three_js_path(), encoding="utf-8") as handle:
            library = handle.read()
        page = render_html(morphology, dark, three_url="about:blank")
        page = page.replace('<script src="about:blank"></script>',
                            "<script>" + library + "</script>")
    else:
        page = render_html(morphology, dark)
    with open(output, "w", encoding="utf-8") as handle:
        handle.write(page)
    return os.path.abspath(output)


LICENCE_NOTE = (
    "The 3D view uses Three.js, which ships inside this installation under "
    "the MIT licence; the licence text is in assets/vendor next to it. "
    "Nothing is downloaded, so the view works with no internet connection.")
