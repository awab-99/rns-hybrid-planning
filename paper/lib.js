// Typesetting helpers for the manuscript (docx-js).
const D = require("docx");
const fs = require("fs");
const { Paragraph, TextRun, Table, TableRow, TableCell, WidthType, BorderStyle, AlignmentType, ShadingType,
  ImageRun, TabStopType, VerticalAlign } = D;

const FONT = "Times New Roman", SANS = "Times New Roman";   // serif throughout
const W = 9412;                                // text width in DXA (A4, 2.2 cm side margins)
const NAVY = "1F3864";

// mini-markup: **bold**, *italic*, _{sub}, ^{sup}
function runs(text, o = {}) {
  const out = []; const re = /(\*\*[^*]+\*\*|\*[^*]+\*|_\{[^}]+\}|\^\{[^}]+\})/g;
  let last = 0, m;
  const base = { font: o.font || FONT, size: o.size || 22, color: o.color, bold: o.bold, italics: o.italics };
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(new TextRun({ ...base, text: text.slice(last, m.index) }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ ...base, text: t.slice(2, -2), bold: true }));
    else if (t.startsWith("*")) out.push(new TextRun({ ...base, text: t.slice(1, -1), italics: true }));
    else if (t.startsWith("_{")) out.push(new TextRun({ ...base, text: t.slice(2, -1), subScript: true }));
    else out.push(new TextRun({ ...base, text: t.slice(2, -1), superScript: true }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ ...base, text: text.slice(last) }));
  return out;
}

const P = (text, o = {}) => new Paragraph({
  alignment: o.align || AlignmentType.JUSTIFIED, spacing: { before: o.before ?? 0, after: o.after ?? 110, line: o.line ?? 268 },
  keepNext: o.keepNext, indent: o.indent, children: runs(text, o),
});
const H1 = (t) => new Paragraph({ heading: D.HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: SANS, size: 24, bold: true, color: NAVY })] });
const H2 = (t) => new Paragraph({ heading: D.HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: SANS, size: 21, bold: true, color: "262626" })] });

function eq(text, n) {
  return new Paragraph({ tabStops: [{ type: TabStopType.CENTER, position: W / 2 }, { type: TabStopType.RIGHT, position: W }],
    spacing: { before: 60, after: 120, line: 276 },
    children: [new TextRun({ text: "\t", font: FONT, size: 22 }), ...runs(text, { size: 22 }), new TextRun({ text: `\t(${n})`, font: FONT, size: 22 })] });
}

const bullet = (text) => new Paragraph({ numbering: { reference: "bul", level: 0 }, alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 70, line: 268 }, children: runs(text) });
const numbered = (text, ref = "num") => new Paragraph({ numbering: { reference: ref, level: 0 }, alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 70, line: 268 }, children: runs(text) });

// ---- figure + caption
function figure(png, size, n, caption, widthPx = 620) {
  const [w, h] = size; const hpx = Math.round(widthPx * h / w);
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 40 },
      children: [new ImageRun({ type: "png", data: fs.readFileSync(png), transformation: { width: widthPx, height: hpx },
        altText: { title: `Figure ${n}`, description: caption.slice(0, 120), name: `fig${n}` } })] }),
    new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 170, line: 240 },
      children: [new TextRun({ text: `Figure ${n}. `, bold: true, font: SANS, size: 17 }), ...runs(caption, { font: FONT, size: 18 })] }),
  ];
}

// ---- three-line table
const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
function tcap(n, text) {
  return new Paragraph({ keepNext: true, alignment: AlignmentType.LEFT, spacing: { before: 160, after: 70, line: 240 },
    children: [new TextRun({ text: `Table ${n}. `, bold: true, font: SANS, size: 17 }), ...runs(text, { font: FONT, size: 18 })] });
}
function table(head, rows, widths, o = {}) {
  const fs_ = o.size || 17; const first = o.firstLeft !== false;
  const mk = (txt, i, isHead, rowIdx, last) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER,
    margins: { top: 35, bottom: 35, left: 70, right: 70 },
    borders: { top: isHead && rowIdx === 0 ? { style: BorderStyle.SINGLE, size: 10, color: "000000" } : none,
      bottom: isHead ? { style: BorderStyle.SINGLE, size: 5, color: "000000" } : (last ? { style: BorderStyle.SINGLE, size: 10, color: "000000" } : none),
      left: none, right: none },
    shading: o.band && !isHead && rowIdx % 2 === 1 ? { type: ShadingType.CLEAR, fill: "F4F6F9", color: "auto" } : undefined,
    children: [new Paragraph({ keepNext: !last, alignment: i === 0 && first ? AlignmentType.LEFT : AlignmentType.CENTER, spacing: { after: 0, line: 228 },
      children: runs(String(txt), { size: fs_, font: isHead ? SANS : FONT, bold: isHead }) })],
  });
  const hr = new TableRow({ tableHeader: true, cantSplit: true, children: head.map((h, i) => mk(h, i, true, 0, false)) });
  const br = rows.map((r, k) => new TableRow({ cantSplit: true, children: r.map((c, i) => mk(c, i, false, k, k === rows.length - 1)) }));
  return new Table({ width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA }, columnWidths: widths, rows: [hr, ...br] });
}
const note = (text) => new Paragraph({ spacing: { before: 50, after: 160, line: 230 }, alignment: AlignmentType.JUSTIFIED, children: runs(text, { size: 16, font: FONT }) });
const f = (x, d = 1) => Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });

module.exports = { D, P, H1, H2, eq, bullet, numbered, figure, table, tcap, note, runs, f, W, FONT, SANS, NAVY };
