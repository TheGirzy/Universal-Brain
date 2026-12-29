(function (root) {
  'use strict';
  root.panelFit = function (panel) {
    const [x0, y0, x1, y1] = panel.area, gap = panel.gap, errors = [];
    const label = item => panel.name + ': ' + item.name;
    panel.items.forEach((a, i) => {
      const [ax0, ay0, ax1, ay1] = a.box;
      const edge = Math.min(ax0 - x0, ay0 - y0, x1 - ax1, y1 - ay1);
      if (edge < gap - 1e-6) errors.push(label(a) + ' is ' + edge.toFixed(3) + ' m from the panel edge, needs ' + gap);
      panel.items.slice(i + 1).forEach(b => {
        const [bx0, by0, bx1, by1] = b.box;
        const space = Math.max(ax0 - bx1, bx0 - ax1, ay0 - by1, by0 - ay1);
        if (space < gap - 1e-6) errors.push(label(a) + ' is ' + space.toFixed(3) + ' m from ' + b.name + ', needs ' + gap);
      });
    });
    if (errors.length) throw new Error('panelFit\n' + errors.join('\n'));
    return panel;
  };
})(typeof window !== 'undefined' ? window : globalThis);
