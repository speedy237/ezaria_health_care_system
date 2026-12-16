// Genere les icones PWA a partir des SVG de marque Ezaria (public/brand). Rejouable.
import { readFile, writeFile, mkdir } from "node:fs/promises";
import sharp from "sharp";

const NUIT = "#06273A";
const mark = await readFile("public/brand/ezaria-mark-on-dark.svg", "utf8");
const inner = mark.replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "").replace(/<title>.*?<\/title>/, "");

// Icone sur fond nuit ; `pad` = part de marge autour du symbole (zone sure maskable : 20 %)
function tile(size, pad, radius) {
  const box = size * (1 - 2 * pad);
  const scale = box / 610;
  const x = (size - 560 * scale) / 2 - 60 * scale;
  const y = (size - 610 * scale) / 2 - 60 * scale;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
<rect width="${size}" height="${size}" rx="${radius}" fill="${NUIT}"/>
<g transform="translate(${x} ${y}) scale(${scale})">${inner}</g></svg>`;
}

await mkdir("public/icons", { recursive: true });
const jobs = [
  ["public/icons/icon-192.png", tile(192, 0.16, 36)],
  ["public/icons/icon-512.png", tile(512, 0.16, 96)],
  ["public/icons/icon-maskable-512.png", tile(512, 0.24, 0)],
  ["src/app/apple-icon.png", tile(180, 0.16, 0)],
];
for (const [out, svg] of jobs) {
  await writeFile(out, await sharp(Buffer.from(svg)).png().toBuffer());
  console.log(out);
}
await writeFile("src/app/icon.svg", tile(64, 0.14, 14));
console.log("src/app/icon.svg");
