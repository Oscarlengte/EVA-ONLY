"""Fast 3D vector & matrix math utilities backed by NumPy (OpenGL column-major conventions)."""

import math
import numpy as np


def vec3(x: float, y: float, z: float) -> np.ndarray:
    return np.array([x, y, z], dtype=np.float32)


def normalize(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-8:
        return np.zeros_like(v, dtype=np.float32)
    return (v / n).astype(np.float32)


def mat4_identity() -> np.ndarray:
    return np.identity(4, dtype=np.float32)


def mat4_perspective(fov_deg: float, aspect: float, near: float, far: float) -> np.ndarray:
    f = 1.0 / math.tan(math.radians(fov_deg) * 0.5)
    m = np.zeros((4, 4), dtype=np.float32)
    m[0, 0] = f / max(aspect, 1e-5)
    m[1, 1] = f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = (2.0 * far * near) / (near - far)
    m[3, 2] = -1.0
    return m


def mat4_look_at(eye: np.ndarray, target: np.ndarray, up: np.ndarray) -> np.ndarray:
    f = normalize(target - eye)
    s = normalize(np.cross(f, up))
    if float(np.linalg.norm(s)) < 1e-5:
        s = vec3(1.0, 0.0, 0.0)
    u = np.cross(s, f)
    m = np.identity(4, dtype=np.float32)
    m[0, 0:3] = s
    m[1, 0:3] = u
    m[2, 0:3] = -f
    m[0, 3] = -float(np.dot(s, eye))
    m[1, 3] = -float(np.dot(u, eye))
    m[2, 3] = float(np.dot(f, eye))
    return m


def mat4_translate(x: float, y: float, z: float) -> np.ndarray:
    m = np.identity(4, dtype=np.float32)
    m[0, 3] = x
    m[1, 3] = y
    m[2, 3] = z
    return m


def mat4_scale(sx: float, sy: float, sz: float) -> np.ndarray:
    m = np.identity(4, dtype=np.float32)
    m[0, 0] = sx
    m[1, 1] = sy
    m[2, 2] = sz
    return m


def mat4_rotate_x(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    m = np.identity(4, dtype=np.float32)
    m[1, 1], m[1, 2] = c, -s
    m[2, 1], m[2, 2] = s, c
    return m


def mat4_rotate_y(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    m = np.identity(4, dtype=np.float32)
    m[0, 0], m[0, 2] = c, s
    m[2, 0], m[2, 2] = -s, c
    return m


def mat4_rotate_z(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    m = np.identity(4, dtype=np.float32)
    m[0, 0], m[0, 1] = c, -s
    m[1, 0], m[1, 1] = s, c
    return m


def mat4_trs(pos, rot_xyz=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)) -> np.ndarray:
    """Compose T * Ry * Rx * Rz * S matrix (row-vector-on-right standard math, transpose for GL)."""
    t = mat4_translate(pos[0], pos[1], pos[2])
    ry = mat4_rotate_y(rot_xyz[1])
    rx = mat4_rotate_x(rot_xyz[0])
    rz = mat4_rotate_z(rot_xyz[2])
    s = mat4_scale(scale[0], scale[1], scale[2])
    return (t @ ry @ rx @ rz @ s).astype(np.float32)


def mat4_look_direction(pos, direction, scale=(1.0, 1.0, 1.0)) -> np.ndarray:
    """Create transform at `pos` whose +Z axis points along `direction`."""
    fwd = normalize(np.asarray(direction, dtype=np.float32))
    if float(np.linalg.norm(fwd)) < 1e-5:
        fwd = vec3(0.0, 0.0, 1.0)
    up_ref = vec3(0.0, 1.0, 0.0)
    if abs(float(np.dot(fwd, up_ref))) > 0.98:
        up_ref = vec3(1.0, 0.0, 0.0)
    right = normalize(np.cross(up_ref, fwd))
    up = np.cross(fwd, right)
    m = np.identity(4, dtype=np.float32)
    m[0:3, 0] = right * scale[0]
    m[0:3, 1] = up * scale[1]
    m[0:3, 2] = fwd * scale[2]
    m[0:3, 3] = pos
    return m.astype(np.float32)


def project_to_screen(world_pos, view: np.ndarray, proj: np.ndarray, width: int, height: int):
    """Project 3D world point to 2D Pygame screen coords (x, y, depth_ok)."""
    p = np.array([world_pos[0], world_pos[1], world_pos[2], 1.0], dtype=np.float32)
    clip = proj @ (view @ p)
    if clip[3] <= 0.01:
        return None
    ndc = clip[:3] / clip[3]
    if ndc[2] < -1.0 or ndc[2] > 1.0:
        return None
    sx = (ndc[0] * 0.5 + 0.5) * width
    sy = (1.0 - (ndc[1] * 0.5 + 0.5)) * height
    return (float(sx), float(sy), float(clip[3]))
