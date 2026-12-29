(function (root) {
  const AXES = {
    front: [0, 0, 1], rear: [0, 0, -1], left: [-1, 0, 0], right: [1, 0, 0], top: [0, 1, 0], under: [0, -1, 0]
  };

  function visibleMeshes() {
    const list = [];
    Outliner.elements.forEach(e => {
      if (e.visibility !== false && e.mesh) list.push(e.mesh);
    });
    return list;
  }

  function bounds(meshes) {
    const box = new THREE.Box3();
    meshes.forEach(m => box.expandByObject(m));
    return box;
  }

  function faceCount() {
    let quads = 0, tris = 0;
    Outliner.elements.forEach(e => {
      if (e.visibility === false) return;
      if (e instanceof Cube) quads += 6;
      else if (e.faces) Object.values(e.faces).forEach(f => {
        const n = f.vertices ? f.vertices.length : 4;
        if (n === 3) tris += 1; else if (n === 4) quads += 1; else tris += Math.max(0, n - 2);
      });
    });
    return { quads, tris, triangles: quads * 2 + tris };
  }

  function buildScene(meshes, clay) {
    const s = new THREE.Scene();
    s.add(new THREE.AmbientLight(0xffffff, clay ? 0.45 : 1.0));
    if (clay) {
      const key = new THREE.DirectionalLight(0xffffff, 0.75);
      key.position.set(0.6, 1, 0.8);
      s.add(key);
      const fill = new THREE.DirectionalLight(0xffffff, 0.25);
      fill.position.set(-0.8, 0.3, -0.6);
      s.add(fill);
    }
    const clayMat = new THREE.MeshLambertMaterial({ color: 0xb8b8b8, side: THREE.DoubleSide });
    meshes.forEach(m => {
      m.updateMatrixWorld(true);
      const c = m.clone(true);
      c.matrixAutoUpdate = false;
      c.matrix.copy(m.matrixWorld);
      c.traverse(o => {
        if (o !== c && o.isMesh === false) return;
        if (clay && o.material) o.material = clayMat;
      });
      c.children.slice().forEach(ch => { if (!ch.isMesh) c.remove(ch); });
      s.add(c);
    });
    return s;
  }

  function camera(kind, dir, center, size, aspect, eye) {
    const radius = Math.max(size.x, size.y, size.z) * 0.5 || 8;
    if (kind === 'ortho') {
      const h = radius * 1.25;
      const cam = new THREE.OrthographicCamera(-h * aspect, h * aspect, h, -h, 0.01, radius * 40);
      cam.position.copy(center).add(new THREE.Vector3(...dir).multiplyScalar(radius * 10));
      if (dir[1] !== 0) cam.up.set(0, 0, -dir[1]);
      cam.lookAt(center);
      return cam;
    }
    const cam = new THREE.PerspectiveCamera(kind === 'eye' ? 60 : 35, aspect, 0.05, radius * 400);
    if (kind === 'eye') {
      cam.position.copy(eye);
    } else {
      const d = radius / Math.tan(THREE.MathUtils.degToRad(17.5)) * 1.15;
      cam.position.copy(center).add(new THREE.Vector3(...dir).normalize().multiplyScalar(d));
    }
    cam.lookAt(center);
    return cam;
  }

  function modelSheet(opts) {
    opts = opts || {};
    const tileW = opts.tileW || 480, tileH = opts.tileH || 360;
    const unitsPerMetre = opts.unitsPerMetre || 16;
    const meshes = visibleMeshes();
    if (!meshes.length) return { ok: false, error: 'no visible elements' };
    const box = bounds(meshes);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const eyeDist = Math.max(3 * unitsPerMetre, Math.max(size.x, size.z) * 1.5);
    const eye = new THREE.Vector3(center.x + eyeDist * 0.35, box.min.y + 1.6 * unitsPerMetre, center.z + eyeDist);
    const views = [
      ['Front +Z', 'ortho', AXES.front, false], ['Rear -Z', 'ortho', AXES.rear, false],
      ['Left -X', 'ortho', AXES.left, false], ['Right +X', 'ortho', AXES.right, false],
      ['Top', 'ortho', AXES.top, false], ['3/4 front', 'persp', [1, 0.7, 1], false],
      ['3/4 rear', 'persp', [-1, 0.7, -1], false], [`Player eye 1.6 m, ${(eyeDist / unitsPerMetre).toFixed(1)} m away`, 'eye', null, false],
      ['Clay front', 'ortho', AXES.front, true], ['Clay left', 'ortho', AXES.left, true],
      ['Clay top', 'ortho', AXES.top, true], ['Clay 3/4', 'persp', [1, 0.7, 1], true]
    ];
    if (opts.underside) views.push(['Underside', 'ortho', AXES.under, false], ['3/4 from below', 'persp', [1, -0.7, 1], false], ['Clay underside', 'ortho', AXES.under, true], ['Clay 3/4 from below', 'persp', [1, -0.7, 1], true]);
    const cols = 4, rows = Math.ceil(views.length / cols);
    const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, alpha: false });
    renderer.setPixelRatio(1);
    renderer.setSize(tileW, tileH, false);
    const sheet = document.createElement('canvas');
    sheet.width = tileW * cols;
    sheet.height = tileH * rows;
    const ctx = sheet.getContext('2d');
    const scenes = { false: buildScene(meshes, false), true: buildScene(meshes, true) };
    views.forEach((v, i) => {
      const [label, kind, dir, clay] = v;
      renderer.setClearColor(clay ? 0x3a3f47 : 0x5a5f68, 1);
      renderer.render(scenes[clay], camera(kind, dir, center, size, tileW / tileH, eye));
      const x = (i % cols) * tileW, y = Math.floor(i / cols) * tileH;
      ctx.drawImage(renderer.domElement, x, y);
      ctx.fillStyle = 'rgba(0,0,0,0.6)';
      ctx.fillRect(x, y, tileW, 26);
      ctx.fillStyle = '#ffffff';
      ctx.font = '18px monospace';
      ctx.fillText(label, x + 8, y + 19);
      ctx.strokeStyle = '#000000';
      ctx.strokeRect(x + 0.5, y + 0.5, tileW - 1, tileH - 1);
    });
    renderer.dispose();
    renderer.forceContextLoss();
    const name = (opts.name || Project.name || 'model').replace(/[^A-Za-z0-9_-]/g, '_');
    const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '_').slice(0, 15);
    if (!opts.outDir) throw new Error('modelSheet needs outDir, a full path');
    const dir = opts.outDir;
    const out = `${dir}/${name}_${opts.label || 'sheet'}_${stamp}.png`;
    const nodefs = require('fs');
    nodefs.mkdirSync(dir, { recursive: true });
    nodefs.writeFileSync(out, Buffer.from(sheet.toDataURL('image/png').split(',')[1], 'base64'));
    const m = v => +(v / unitsPerMetre).toFixed(3);
    return {
      ok: true, path: out, project: Project.name, elements: meshes.length,
      size_m: [m(size.x), m(size.y), m(size.z)], faces: faceCount(), sheet_px: [sheet.width, sheet.height]
    };
  }

  root.modelSheet = modelSheet;
})(window);
