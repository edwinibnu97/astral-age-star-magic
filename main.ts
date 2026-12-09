// Astral Age — entrypoint (make.fun program/v1).
//
// Copies this entry's still sheet (keyframes.jpg, made from video.mp4
// with the competition's exact ffmpeg commands) to /output/entry.png
// (or $MAKEFUN_OUTPUT_DIR when the grader sets it) and prints that path.
//
// The video itself was made beforehand by generate_video.py +
// generate_audio.py in this repository; this file only hands in the sheet
// the judge sees.
import { copyFileSync, existsSync, mkdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const sheet = join(here, "keyframes.jpg");
const outDir = process.env.MAKEFUN_OUTPUT_DIR ?? "/output";
const out = join(outDir, "entry.png");

if (!existsSync(sheet)) {
  throw new Error(`astral age: keyframes.jpg not found next to ${here}`);
}
// The gate refuses /output/entry.png over 1 MiB (1,048,576 bytes): fail
// loudly here instead of handing in a sheet the judge never sees.
const size = statSync(sheet).size;
if (size > 1048576) {
  throw new Error(
    `astral age: keyframes.jpg is ${size} bytes, over the 1 MiB gate; ` +
      `re-make it with -q:v 8 in the tile command`,
  );
}
mkdirSync(outDir, { recursive: true });
copyFileSync(sheet, out);
console.log(`${out} (${size} bytes)`);
