import { useCallback, useEffect, useRef, useState } from 'react';

/** The camera of this device. The picture is cut to the middle square, as the eye sees it. */
export function useCamera(on: boolean) {
  const video = useRef<HTMLVideoElement>(null);
  const [state, setState] = useState<'off' | 'asking' | 'on' | 'refused'>('off');
  useEffect(() => {
    if (!on) { setState('off'); return; }
    let stream: MediaStream | undefined, over = false;
    setState('asking');
    const media = navigator.mediaDevices as MediaDevices | undefined;
    (media ? media.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 960 } } }) : Promise.reject(new Error('no camera'))).then(async (s) => {
      if (over) { s.getTracks().forEach((t) => t.stop()); return; }
      stream = s;
      if (video.current) { video.current.srcObject = s; await video.current.play().catch(() => undefined); }
      setState('on');
    }).catch(() => { if (!over) setState('refused'); });
    return () => { over = true; stream?.getTracks().forEach((t) => t.stop()); };
  }, [on]);
  const snap = useCallback((side: number) => {
    const v = video.current;
    if (!v?.videoWidth) return null;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = side;
    const cut = Math.min(v.videoWidth, v.videoHeight);
    canvas.getContext('2d', { willReadFrequently: side < 100 })!.drawImage(v, (v.videoWidth - cut) / 2, (v.videoHeight - cut) / 2, cut, cut, 0, 0, side, side);
    return canvas;
  }, []);
  const photo = useCallback(() => snap(640)?.toDataURL('image/jpeg', 0.9).split(',')[1] ?? null, [snap]);
  return { video, state, snap, photo };
}

/** Says "now" once for each product: something moved, and then it lay still. */
export function stillness() {
  let last: number[] | null = null, moved = true, calm = 0;
  return (pixels: Uint8ClampedArray): boolean => {
    const now: number[] = [];
    for (let i = 0; i < pixels.length; i += 4) now.push((pixels[i]! + pixels[i + 1]! + pixels[i + 2]!) / 3);
    const change = last ? now.reduce((sum, v, i) => sum + Math.abs(v - last![i]!), 0) / now.length : 255;
    last = now;
    if (change > 5) { moved = true; calm = 0; return false; }
    calm++;
    if (moved && calm >= 3) { moved = false; return true; }
    return false;
  };
}
