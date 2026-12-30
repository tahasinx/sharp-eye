import { execFileSync } from 'node:child_process';
/** A film for the browser's camera: the damaged plate slides in, lies still for three seconds, and slides out. */
export default function film() {
  execFileSync(process.env.PYTHON ?? 'python', ['-c', `
import os
from PIL import Image
plate = Image.open("../sharp_eye/photos/KM-24/belt-02.webp").convert("RGB").resize((480, 480)).point(lambda v: 16 + v * 219 / 255)  # the browser stretches video levels
os.makedirs("../data", exist_ok=True)
with open("../data/belt.mjpeg", "wb") as film:
    for x in [*range(-480, 80, 40), *[80] * 90, *range(120, 640, 40)]:
        frame = Image.new("RGB", (640, 480), (52, 54, 60)); frame.paste(plate, (x, 0)); frame.save(film, "JPEG", quality=92)
`]);
}
