"""Extracted/adapted from PiriView-Full 2d65b648, owner-authorized imaging scope.
See docs/FULL_IMAGING_PARITY.md for provenance and integration changes.
"""
import re
import numpy as np

def pet_colormap_rgb(gray, color_map):
    """Convert an 8-bit PET image to RGB without adding a new dependency."""
    data = np.ascontiguousarray(gray, dtype=np.uint8)
    x = data.astype(np.float32) / 255.0
    key = re.sub('[^a-z0-9]+', '', str(color_map or '').strip().lower())

    def _rgb(r, g, b):
        stacked = np.stack((r, g, b), axis=-1)
        return np.ascontiguousarray(np.clip(stacked * 255.0, 0.0, 255.0), dtype=np.uint8)
    if key in {'', 'gray', 'grey', 'grayscale', 'greyscale', 'bw', 'blackwhite'}:
        return np.ascontiguousarray(np.stack((data, data, data), axis=-1), dtype=np.uint8)
    if 'hot' in key or key in {'iron', 'hotiron', 'hotmetal'}:
        r = np.clip(3.0 * x, 0.0, 1.0)
        g = np.clip(3.0 * x - 1.0, 0.0, 1.0)
        b = np.clip(3.0 * x - 2.0, 0.0, 1.0)
        return _rgb(r, g, b)
    # Full get_fusion_colormap_lut is also used for reference PET display.
    if key == 'green':
        return _rgb(0.15*x, x, 0.15*x)
    if key == 'magenta':
        return _rgb(x, 0.1*x, x)
    if key in {'cool', 'coolmap'}:
        return _rgb(x, 1.0 - x, np.ones_like(x))
    if key in {'rainbow', 'jet', 'spectrum', 'spectral'}:
        r = np.clip(1.5 - np.abs(4.0 * x - 3.0), 0.0, 1.0)
        g = np.clip(1.5 - np.abs(4.0 * x - 2.0), 0.0, 1.0)
        b = np.clip(1.5 - np.abs(4.0 * x - 1.0), 0.0, 1.0)
        return _rgb(r, g, b)
    anchor_maps = {'viridis': ((0.267, 0.005, 0.329), (0.23, 0.322, 0.546), (0.128, 0.567, 0.551), (0.369, 0.789, 0.383), (0.993, 0.906, 0.144)), 'plasma': ((0.05, 0.03, 0.528), (0.494, 0.012, 0.658), (0.798, 0.28, 0.47), (0.973, 0.586, 0.252), (0.94, 0.975, 0.131)), 'inferno': ((0.002, 0.001, 0.014), (0.258, 0.039, 0.406), (0.578, 0.148, 0.404), (0.865, 0.317, 0.226), (0.988, 0.998, 0.645)), 'magma': ((0.001, 0.0, 0.014), (0.251, 0.038, 0.404), (0.55, 0.161, 0.506), (0.868, 0.288, 0.409), (0.987, 0.991, 0.75))}
    anchors = anchor_maps.get(key)
    if anchors is not None:
        points = np.linspace(0.0, 1.0, len(anchors), dtype=np.float32)
        flat = x.reshape(-1)
        channels = []
        for channel in range(3):
            values = np.array([item[channel] for item in anchors], dtype=np.float32)
            channels.append(np.interp(flat, points, values).reshape(x.shape))
        return _rgb(channels[0], channels[1], channels[2])
    return np.ascontiguousarray(np.stack((data, data, data), axis=-1), dtype=np.uint8)
