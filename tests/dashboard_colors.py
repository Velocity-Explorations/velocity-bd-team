"""The sitewide v2 palette (SV1, docs/design/sitewide-v2) as the browser computes it, for the dashboard's browser suites.

Grey by default; yellow where someone must act; green for moving a call forward or a win; orange for late or at risk;
red for failed or blocked; and no blue for any state or type.
"""
from __future__ import annotations

import json

INK = "rgb(245, 245, 245)"
INK_2 = "rgb(190, 190, 190)"
INK_3 = "rgb(149, 149, 149)"
INK_4 = "rgb(117, 117, 117)"
LINE = "rgb(67, 67, 67)"
LINE_STRONG = "rgb(85, 85, 85)"
SURFACE = "rgb(38, 38, 38)"
APPROVE = "rgb(128, 219, 162)"
CAUTION = "rgb(250, 179, 109)"
CONFLICT = "rgb(255, 165, 157)"
ACCENT = "rgb(255, 203, 3)"
INFO = ["rgb(126, 204, 255)", "rgb(57, 119, 168)", "rgb(23, 40, 54)"]   # --info, --info-line, --info-wash

# Every element in the page's main whose text, drawn border or fill is the info blue. The proposal workspace keeps its
# own colors (WV17), and the color team diamonds wear their gates' colors (SV1), so both are left out.
BLUE = """() => {
  const blue = %s;
  const found = [];
  for (const el of document.querySelectorAll('main *')) {
    if (el.closest('.ws-page') || el.classList.contains('dia')) continue;   // a gate's diamond wears its gate's color
    const s = getComputedStyle(el);
    const borders = ['Top', 'Right', 'Bottom', 'Left']
      .filter((side) => parseFloat(s['border' + side + 'Width']) > 0).map((side) => s['border' + side + 'Color']);
    if ([s.color, s.backgroundColor, ...borders].some((v) => blue.includes(v))) {
      found.push(`${el.tagName.toLowerCase()}.${el.className}: ${(el.textContent || '').trim().slice(0, 40)}`);
    }
  }
  return found;
}""" % json.dumps(INFO)

# An element's text color, weight, fill and border color.
LOOK = """(el) => {
  const s = getComputedStyle(el);
  return {color: s.color, weight: s.fontWeight, fill: s.backgroundColor, border: s.borderTopColor};
}"""
