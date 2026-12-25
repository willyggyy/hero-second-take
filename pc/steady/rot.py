"""rotation helpers, all on stacks of matrices or rotation vectors"""
import numpy as np


def exp(w):
    w = np.asarray(w, float)
    a = np.linalg.norm(w, axis=-1)[..., None, None]
    k = np.zeros(w.shape[:-1] + (3, 3))
    k[..., 0, 1], k[..., 0, 2], k[..., 1, 2] = -w[..., 2], w[..., 1], -w[..., 0]
    k -= np.swapaxes(k, -1, -2)
    s = np.sinc(a / np.pi)
    c = 0.5 * np.sinc(a / (2 * np.pi)) ** 2
    return np.eye(3) + s * k + c * (k @ k)


def log(r):
    v = np.stack([r[..., 2, 1] - r[..., 1, 2], r[..., 0, 2] - r[..., 2, 0], r[..., 1, 0] - r[..., 0, 1]], -1) / 2
    s = np.linalg.norm(v, axis=-1)
    a = np.arctan2(s, (np.trace(r, axis1=-2, axis2=-1) - 1) / 2)
    return v * np.where(s < 1e-9, 1.0, a / np.maximum(s, 1e-12))[..., None]


def clean(r):
    u, _, v = np.linalg.svd(r)
    d = np.ones(r.shape[:-1])
    d[..., 2] = np.sign(np.linalg.det(u @ v))
    return (u * d[..., None, :]) @ v


def turn(w, v):
    """v turned by the small rotation vector w (error below 1e-5 rad for angles up to 2 degrees)"""
    c = np.cross(w, v)
    return v + c + 0.5 * np.cross(w, c)


def between(a, b, weight):
    """rotations A with b = A a for stacks of point sets (n, k, 3), weighted least squares"""
    return clean(np.swapaxes(b * weight[..., None], 1, 2) @ a)
