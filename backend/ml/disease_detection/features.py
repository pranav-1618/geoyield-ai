"""Shared leaf-image feature extractor using Pillow and NumPy (zero TensorFlow dependency)."""
import numpy as np
from PIL import Image

IMAGE_SIZE = 128


def extract_features(img: Image.Image) -> np.ndarray:
    """Extract color, spatial, vegetation-index, gradient, and texture features from a leaf image."""
    rgb_img = img.convert("RGB").resize((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR)
    hsv_img = rgb_img.convert("HSV")

    rgb = np.asarray(rgb_img, dtype=np.float32) / 255.0
    hsv = np.asarray(hsv_img, dtype=np.float32) / 255.0
    feats: list[np.ndarray] = []

    # 1. Global RGB & HSV histograms (16 bins each -> 96 features)
    for arr in (rgb, hsv):
        for ch in range(3):
            hist, _ = np.histogram(arr[:, :, ch], bins=16, range=(0.0, 1.0))
            feats.append(hist.astype(np.float32) / (IMAGE_SIZE * IMAGE_SIZE))

    # 2. 3x3 spatial grid means & stds for RGB & HSV (9 * 12 = 108 features)
    step = IMAGE_SIZE // 3
    for r in range(3):
        for c in range(3):
            r0, r1 = r * step, (r + 1) * step if r < 2 else IMAGE_SIZE
            c0, c1 = c * step, (c + 1) * step if c < 2 else IMAGE_SIZE
            for arr in (rgb, hsv):
                patch = arr[r0:r1, c0:c1]
                feats.append(patch.mean(axis=(0, 1)))
                feats.append(patch.std(axis=(0, 1)))

    # 3. Plant health / lesion color indices (10 features)
    R, G, B = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    exg = 2.0 * G - R - B
    gr_ratio = (G - R) / (G + R + 1e-4)
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    green_mask = (G > R) & (G > B) & (S > 0.15)
    yellow_mask = (R > 0.45) & (G > 0.40) & (B < 0.35) & (S > 0.2)
    brown_mask = (R > G) & (G > B) & (V < 0.55) & (V > 0.1)
    bright_mask = (V > 0.78) & (S < 0.25)
    feats.append(np.array([
        exg.mean(), exg.std(),
        gr_ratio.mean(), gr_ratio.std(),
        float(green_mask.mean()),
        float(yellow_mask.mean()),
        float(brown_mask.mean()),
        float(bright_mask.mean()),
        float((V < 0.15).mean()),
        float(S.mean()),
    ], dtype=np.float32))

    # 4. Gradient magnitude & 8-bin orientation histogram (global + 2x2 quadrants -> 45 features)
    gray = 0.299 * R + 0.587 * G + 0.114 * B
    gx = np.zeros_like(gray)
    gy = np.zeros_like(gray)
    gx[:, 1:-1] = gray[:, 2:] - gray[:, :-2]
    gy[1:-1, :] = gray[2:, :] - gray[:-2, :]
    mag = np.hypot(gx, gy)
    ang = (np.arctan2(gy, gx) + np.pi) / (2.0 * np.pi)  # 0..1

    half = IMAGE_SIZE // 2
    regions = [(0, IMAGE_SIZE, 0, IMAGE_SIZE), (0, half, 0, half), (0, half, half, IMAGE_SIZE),
               (half, IMAGE_SIZE, 0, half), (half, IMAGE_SIZE, half, IMAGE_SIZE)]
    for r0, r1, c0, c1 in regions:
        rmag = mag[r0:r1, c0:c1]
        rang = ang[r0:r1, c0:c1]
        ohist, _ = np.histogram(rang, bins=8, range=(0.0, 1.0), weights=rmag)
        s = float(ohist.sum()) + 1e-6
        feats.append((ohist / s).astype(np.float32))
        feats.append(np.array([rmag.mean()], dtype=np.float32))

    # 5. Laplacian high-frequency lesion/spot texture energy (global + 2x2 -> 10 features)
    lap = (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1] + gray[2:, 1:-1]
        + gray[1:-1, :-2] + gray[1:-1, 2:]
    )
    lap_abs = np.abs(lap)
    feats.append(np.array([lap_abs.mean(), lap_abs.std()], dtype=np.float32))
    lh = lap_abs.shape[0] // 2
    lw = lap_abs.shape[1] // 2
    for rr0, rr1 in ((0, lh), (lh, lap_abs.shape[0])):
        for cc0, cc1 in ((0, lw), (lw, lap_abs.shape[1])):
            sub = lap_abs[rr0:rr1, cc0:cc1]
            feats.append(np.array([sub.mean(), sub.std()], dtype=np.float32))

    return np.concatenate(feats).astype(np.float32)
