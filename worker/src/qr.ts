// QR code rendered locally as SVG (no third-party QR service). Uses the MIT-licensed qrcode-generator.
import qrcode from "qrcode-generator";
import { escapeHtml } from "./http";

export function qrSvg(text: string, opts: { dark?: string; light?: string; margin?: number } = {}): string {
  const qr = qrcode(0, "M");
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  const m = opts.margin ?? 4;
  const size = n + 2 * m;
  let path = "";
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      if (qr.isDark(r, c)) path += `M${c + m} ${r + m}h1v1h-1z`;
    }
  }
  const dark = /^#[0-9a-fA-F]{3,8}$/.test(opts.dark ?? "") ? opts.dark : "#000";
  const light = /^#[0-9a-fA-F]{3,8}$/.test(opts.light ?? "") ? opts.light : "#fff";
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${size} ${size}" shape-rendering="crispEdges" role="img" aria-label="QR code for ${escapeHtml(text)}"><title>${escapeHtml(text)}</title><rect width="100%" height="100%" fill="${light}"/><path d="${path}" fill="${dark}"/></svg>`;
}
