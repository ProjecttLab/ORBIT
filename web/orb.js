// One static, locally drawn planet. No animation loop or GPU dependency.
(() => {
  const c = document.getElementById("orb"),
    g = c.getContext("2d");
  g.scale(2, 2);
  g.translate(400, 121);
  let seed = 347;
  function rand() {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  }
  const noise = Array.from({ length: 65536 }, rand);
  function smooth(t) {
    return t * t * (3 - 2 * t);
  }
  function n(x, y) {
    const i = Math.floor(x),
      j = Math.floor(y),
      a = smooth(x - i),
      b = smooth(y - j);
    function v(k, l) {
      return noise[(k & 255) + ((l & 255) << 8)];
    }
    return (
      ((1 - a) * v(i, j) + a * v(i + 1, j)) * (1 - b) +
      ((1 - a) * v(i, j + 1) + a * v(i + 1, j + 1)) * b
    );
  }
  function glow(x, y, r, rgb, a, squash = 1) {
    g.save();
    g.translate(x, y);
    g.scale(1, squash);
    const grad = g.createRadialGradient(0, 0, 0, 0, 0, r);
    for (const [k, t] of [
      [0, 1],
      [0.3, 0.54],
      [0.65, 0.12],
      [1, 0],
    ])
      grad.addColorStop(k, "rgba(" + rgb + "," + a * t + ")");
    g.fillStyle = grad;
    g.fillRect(-r, -r, 2 * r, 2 * r);
    g.restore();
  }
  glow(0, 0, 330, "34,75,214", 0.34, 0.39);
  glow(-13, -30, 139, "46,100,255", 0.78, 0.8);
  for (let i = 0; i < 530; i++) {
    const x = rand() * 760 - 380,
      y = rand() * 233 - 118;
    const fade = Math.max(0, 1 - (x / 385) ** 2 - (y / 120) ** 2);
    const size = 0.2 + rand() ** 5 * 1.05;
    g.fillStyle = "rgba(175,211,255," + rand() * 0.96 * fade + ")";
    g.beginPath();
    g.arc(x, y, size, 0, 7);
    g.fill();
    if (size > 1) glow(x, y, 5, "71,149,255", fade * 0.7);
  }
  function ring(rx, ry, rot, a, front) {
    g.save();
    g.rotate(rot);
    g.beginPath();
    g.ellipse(
      0,
      0,
      rx,
      ry,
      0,
      front ? 0 : Math.PI,
      front ? Math.PI : Math.PI * 2,
    );
    const grad = g.createLinearGradient(-rx, 0, rx, 0);
    for (const [p, k] of [
      [0, 0.14],
      [0.22, 0.75],
      [0.37, 0.98],
      [0.54, 0.85],
      [0.76, 0.66],
      [1, 0.18],
    ]) {
      grad.addColorStop(p, "rgba(142,192,255," + a * k + ")");
    }
    g.strokeStyle = grad;
    g.lineWidth = 0.78;
    if (a > 0.75) {
      g.shadowColor = "#5084ff";
      g.shadowBlur = 7;
    }
    g.stroke();
    g.restore();
  }
  const rings = [
    [218, 38, -0.22, 0.58],
    [191, 34, -0.245, 1],
    [253, 45, -0.18, 0.24],
    [165, 32, -0.26, 0.28],
  ];
  rings.forEach((r) => ring(...r, false));
  const R = 71,
    pix = g.createImageData(4 * R, 4 * R);
  for (let i = 0; i < pix.width * pix.height; i++) {
    const x = ((i % pix.width) + 0.5) / 2 / R - 1,
      y = (Math.floor(i / pix.width) + 0.5) / 2 / R - 1;
    const rad = Math.hypot(x, y);
    if (rad > 1) continue;
    const z = Math.sqrt(1 - rad * rad),
      u = Math.atan2(x, z),
      w = Math.asin(y);
    const sun = Math.max(0, -x * 0.5 - y * 0.866 - z * 0.12);
    const v = w + 0.27 * u + 0.11 * n(3 * u, 4 * w);
    let dust = 0;
    for (let f = 1; f < 90; f *= 2)
      dust += (n(f * 4 * u, f * 11 * v) - 0.5) / Math.pow(f, 0.44);
    const cloud = Math.max(0.05, 0.54 + dust) * sun ** 1.6;
    const haze = Math.exp(-z * 3.4) * (0.2 + sun * 1.3);
    const rim = Math.exp(-z * 15) * (0.35 + sun * 1.8);
    const grain = rand() * 4;
    pix.data.set(
      [
        4 + 11 * sun + 38 * cloud + 55 * haze + 168 * rim + grain,
        10 + 44 * sun + 82 * cloud + 143 * haze + 188 * rim + grain,
        27 + 148 * sun + 89 * cloud + 230 * haze + 206 * rim + grain,
        255,
      ],
      4 * i,
    );
  }
  // Composite only the disk, preserving the distant stars behind it.
  const disk = document.createElement("canvas");
  disk.width = disk.height = R * 4;
  disk.getContext("2d").putImageData(pix, 0, 0);
  g.drawImage(disk, -R, -R, 2 * R, 2 * R);
  rings.forEach((r) => ring(...r, true));
  g.globalCompositeOperation = "lighter";
  glow(-34, -62, 41, "52,123,255", 0.7);
  glow(-34, -62, 13, "122,195,255", 0.85, 0.48);
  for (const [x, y, r] of [
    [-141, 57, 2.1],
    [152, -16, 2.4],
    [-219, 25, 1.45],
    [92, -74, 1],
    [-116, -46, 1.2],
    [57, 81, 0.9],
  ]) {
    glow(x, y, r * 6, "51,113,255", 1);
    g.beginPath();
    g.arc(x, y, r, 0, 7);
    g.fillStyle = "#d1ebff";
    g.fill();
  }
})();
