"""OpenGL 3.3 Core cel-shading 3D renderer with anime ink outlines, A.T. Field shader, and 2D HUD overlay."""

from __future__ import annotations

import ctypes
import math
import numpy as np
from OpenGL.GL import (
    GL_ALPHA,
    GL_ARRAY_BUFFER,
    GL_BACK,
    GL_BLEND,
    GL_CLAMP_TO_EDGE,
    GL_COLOR_ATTACHMENT0,
    GL_COLOR_BUFFER_BIT,
    GL_COMPILE_STATUS,
    GL_CULL_FACE,
    GL_DEPTH_ATTACHMENT,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_COMPONENT24,
    GL_DEPTH_TEST,
    GL_FALSE,
    GL_FLOAT,
    GL_FRAGMENT_SHADER,
    GL_FRAMEBUFFER,
    GL_FRAMEBUFFER_COMPLETE,
    GL_FRONT,
    GL_INT,
    GL_LEQUAL,
    GL_LINEAR,
    GL_LINES,
    GL_LINE_STRIP,
    GL_LINK_STATUS,
    GL_ONE,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_RENDERBUFFER,
    GL_RGBA,
    GL_RGBA8,
    GL_SRC_ALPHA,
    GL_STATIC_DRAW,
    GL_STREAM_DRAW,
    GL_TEXTURE0,
    GL_TEXTURE1,
    GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_TRIANGLES,
    GL_TRIANGLE_STRIP,
    GL_TRUE,
    GL_UNSIGNED_BYTE,
    GL_VERTEX_SHADER,
    glActiveTexture,
    glAttachShader,
    glBindBuffer,
    glBindFramebuffer,
    glBindRenderbuffer,
    glBindTexture,
    glBindVertexArray,
    glBlendFunc,
    glBufferData,
    glCheckFramebufferStatus,
    glClear,
    glClearColor,
    glCompileShader,
    glCreateProgram,
    glCreateShader,
    glCullFace,
    glDeleteBuffers,
    glDeleteFramebuffers,
    glDeleteRenderbuffers,
    glDeleteShader,
    glDeleteTextures,
    glDeleteVertexArrays,
    glDepthFunc,
    glDepthMask,
    glDisable,
    glDrawArrays,
    glEnable,
    glEnableVertexAttribArray,
    glFramebufferRenderbuffer,
    glFramebufferTexture2D,
    glGenBuffers,
    glGenFramebuffers,
    glGenRenderbuffers,
    glGenTextures,
    glGenVertexArrays,
    glGetProgramInfoLog,
    glGetProgramiv,
    glGetShaderInfoLog,
    glGetShaderiv,
    glGetUniformLocation,
    glLineWidth,
    glLinkProgram,
    glRenderbufferStorage,
    glShaderSource,
    glTexImage2D,
    glTexParameteri,
    glTexSubImage2D,
    glUniform1f,
    glUniform1i,
    glUniform2f,
    glUniform3f,
    glUniform4f,
    glUniformMatrix4fv,
    glUseProgram,
    glVertexAttribIPointer,
    glVertexAttribPointer,
    glViewport,
)
import pygame

from src.config import FOG_COLOR, SKY_HORIZON, SKY_MID, SKY_ZENITH, SUN_DIR
from src.math3d import normalize


# ---------------------------------------------------------------------------
# GLSL Shaders
# ---------------------------------------------------------------------------

CEL_VS = """
#version 330 core
layout (location = 0) in vec3 aPos;
layout (location = 1) in vec3 aNormal;
layout (location = 2) in vec3 aColor;
layout (location = 3) in vec3 aSmoothNormal;
layout (location = 4) in vec2 aUV;
layout (location = 5) in ivec4 aBoneIds;
layout (location = 6) in vec4 aBoneWeights;

uniform mat4 uModel;
uniform mat4 uView;
uniform mat4 uProj;
uniform int uSkinned;
uniform mat4 uBones[80];

out vec3 vWorldPos;
out vec3 vNormal;
out vec3 vColor;
out vec2 vUV;

void main() {
    vec4 localPos = vec4(aPos, 1.0);
    vec3 localNrm = aNormal;
    if (uSkinned == 1) {
        mat4 skinMat = uBones[aBoneIds.x] * aBoneWeights.x
                     + uBones[aBoneIds.y] * aBoneWeights.y
                     + uBones[aBoneIds.z] * aBoneWeights.z
                     + uBones[aBoneIds.w] * aBoneWeights.w;
        localPos = skinMat * localPos;
        localNrm = normalize(mat3(skinMat) * localNrm);
    }
    vec4 wp = uModel * localPos;
    vWorldPos = wp.xyz;
    vNormal = normalize(mat3(uModel) * localNrm);
    vColor = aColor;
    vUV = aUV;
    gl_Position = uProj * uView * wp;
}
"""

CEL_FS = """
#version 330 core
in vec3 vWorldPos;
in vec3 vNormal;
in vec3 vColor;
in vec2 vUV;

uniform vec3 uLightDir;
uniform vec3 uCameraPos;
uniform vec3 uColorTint;
uniform float uEmissive;
uniform vec3 uFogColor;
uniform float uFogDensity;
uniform vec3 uRimColor;
uniform vec3 uShadowTint;
uniform float uBerserk;
uniform float uAlpha;
uniform int uUseTex;
uniform sampler2D uDiffuseTex;

out vec4 FragColor;

void main() {
    vec3 N = normalize(vNormal);
    vec3 L = normalize(uLightDir);
    vec3 V = normalize(uCameraPos - vWorldPos);
    vec3 H = normalize(L + V);

    float ndotl = dot(N, L);
    // 3-step Gainax anime cel-shading ramp with chapter-themed shadow tint
    vec3 shade;
    if (ndotl > 0.42) {
        shade = vec3(1.14, 1.07, 0.98);
    } else if (ndotl > 0.02) {
        shade = vec3(0.86, 0.80, 0.84);
    } else {
        shade = uShadowTint;
    }

    // Sharp anime specular band
    float spec = smoothstep(0.90, 0.96, max(dot(N, H), 0.0)) * 0.44;

    // Chapter-themed anime rim light (shifts crimson-neon during Berserk)
    float fresnel = pow(1.0 - max(dot(N, V), 0.0), 2.8);
    vec3 rimColor = mix(uRimColor, vec3(1.0, 0.12, 0.24), uBerserk);
    vec3 rim = rimColor * smoothstep(0.32, 0.72, fresnel) * 0.58;

    vec3 texCol = (uUseTex == 1) ? texture(uDiffuseTex, vUV).rgb : vec3(1.0);
    vec3 base = vColor * texCol * uColorTint;
    vec3 lit = base * shade + vec3(1.0, 0.92, 0.84) * spec + rim;
    vec3 col = mix(lit, base * 1.45, clamp(uEmissive, 0.0, 1.0));

    // Distance atmospheric haze
    float dist = length(uCameraPos - vWorldPos);
    float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.55));
    fogFactor = clamp(fogFactor, 0.0, 0.88);
    vec3 finalFog = mix(uFogColor, vec3(0.55, 0.08, 0.14), uBerserk * 0.55);
    col = mix(col, finalFog, fogFactor * (1.0 - uEmissive * 0.65));

    FragColor = vec4(col, uAlpha);
}
"""

OUTLINE_VS = """
#version 330 core
layout (location = 0) in vec3 aPos;
layout (location = 1) in vec3 aNormal;
layout (location = 2) in vec3 aColor;
layout (location = 3) in vec3 aSmoothNormal;
layout (location = 4) in vec2 aUV;
layout (location = 5) in ivec4 aBoneIds;
layout (location = 6) in vec4 aBoneWeights;

uniform mat4 uModel;
uniform mat4 uView;
uniform mat4 uProj;
uniform float uOutlineWidth;
uniform int uSkinned;
uniform mat4 uBones[80];

void main() {
    vec4 localPos = vec4(aPos, 1.0);
    vec3 localSmooth = aSmoothNormal;
    if (uSkinned == 1) {
        mat4 skinMat = uBones[aBoneIds.x] * aBoneWeights.x
                     + uBones[aBoneIds.y] * aBoneWeights.y
                     + uBones[aBoneIds.z] * aBoneWeights.z
                     + uBones[aBoneIds.w] * aBoneWeights.w;
        localPos = skinMat * localPos;
        localSmooth = normalize(mat3(skinMat) * localSmooth);
    }
    vec4 wp = uModel * localPos;
    vec3 wn = normalize(mat3(uModel) * localSmooth);
    vec4 vp = uView * wp;
    float dist = max(-vp.z, 1.0);
    // Keep ink lines crisp across viewing distances
    float thickness = uOutlineWidth * clamp(dist * 0.022, 0.55, 2.8);
    wp.xyz += wn * thickness;
    gl_Position = uProj * uView * wp;
}
"""

OUTLINE_FS = """
#version 330 core
uniform vec3 uOutlineColor;
out vec4 FragColor;

void main() {
    FragColor = vec4(uOutlineColor, 1.0);
}
"""

SKY_VS = """
#version 330 core
layout (location = 0) in vec2 aPos;
out vec2 vUV;
void main() {
    vUV = aPos * 0.5 + 0.5;
    gl_Position = vec4(aPos, 0.9999, 1.0);
}
"""

SKY_FS = """
#version 330 core
in vec2 vUV;
uniform vec3 uZenith;
uniform vec3 uMid;
uniform vec3 uHorizon;
uniform vec3 uCloudColor;
uniform vec3 uSunColor;
uniform int uSkyMode;
uniform float uYaw;
uniform float uPitch;
uniform float uTime;
uniform float uBerserk;

out vec4 FragColor;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    // Vertical sky gradient reactive to camera pitch
    float h = clamp(vUV.y + uPitch * 0.55, 0.0, 1.0);
    vec3 zCol = mix(uZenith, vec3(0.24, 0.03, 0.08), uBerserk * 0.75);
    vec3 mCol = mix(uMid, vec3(0.68, 0.07, 0.12), uBerserk * 0.75);
    vec3 hCol = mix(uHorizon, vec3(1.0, 0.24, 0.14), uBerserk * 0.65);

    vec3 col;
    if (h < 0.42) {
        col = mix(hCol, mCol, smoothstep(0.0, 0.42, h));
    } else {
        col = mix(mCol, zCol, smoothstep(0.42, 1.0, h));
    }

    // Stylized horizontal anime cloud / atmospheric ribbons
    float cloudBand = sin((vUV.x * 6.0 + uYaw * 1.4) + uTime * 0.04) * 0.5 + 0.5;
    float cloudBand2 = cos((vUV.x * 11.0 + uYaw * 2.1) - uTime * 0.025) * 0.5 + 0.5;
    float cloudMask = smoothstep(0.16, 0.34, h) * (1.0 - smoothstep(0.48, 0.78, h));
    float clouds = smoothstep(0.56, 0.78, cloudBand * 0.65 + cloudBand2 * 0.35) * cloudMask;
    col = mix(col, uCloudColor, clouds * 0.34);

    if (uSkyMode == 1) {
        // Chapter 2: Operation Yashima Midnight Starfield + Silver-Blue Crescent Moon + High-Voltage Horizon Glow
        vec2 starUV = vec2(fract(vUV.x + uYaw / 6.2831853) * 140.0, h * 75.0);
        vec2 cell = floor(starUV);
        vec2 f = fract(starUV) - 0.5;
        float rnd = hash21(cell);
        if (rnd > 0.945 && h > 0.28) {
            float twinkle = 0.55 + 0.45 * sin(uTime * (2.5 + rnd * 6.0) + rnd * 40.0);
            float star = smoothstep(0.28, 0.03, length(f)) * twinkle * smoothstep(0.28, 0.50, h);
            col += vec3(0.82, 0.92, 1.0) * star * 1.15;
        }
        // Cold luminous midnight moon
        float moonX = fract(0.58 - uYaw / 6.2831853);
        float dx = min(abs(vUV.x - moonX), 1.0 - abs(vUV.x - moonX)) * 1.777;
        float dy = h - 0.64;
        float md = sqrt(dx * dx + dy * dy);
        float moonDisc = 1.0 - smoothstep(0.052, 0.060, md);
        float moonHalo = exp(-md * 6.5) * 0.62;
        col += uSunColor * moonHalo + vec3(0.92, 0.97, 1.0) * moonDisc * 0.95;

        // Subtle electric-blue horizon energy surge (180,000,000 kW grid)
        float surge = exp(-abs(h - 0.12) * 10.0) * (0.28 + 0.08 * sin(uTime * 3.0 + vUV.x * 12.0));
        col += vec3(0.18, 0.72, 1.0) * surge;
    } else if (uSkyMode == 2) {
        // Chapter 3: GeoFront Underground Cavern Dome + Shattered 18th Armor Plate Crimson Breach!
        // Ribbed subterranean ceiling structural grid arcs high above
        float rib = abs(sin((vUV.x * 16.0 + uYaw * 2.55) * 3.14159));
        float domeMask = smoothstep(0.45, 0.85, h);
        col = mix(col, vec3(0.08, 0.03, 0.05), domeMask * (0.35 + 0.35 * smoothstep(0.85, 0.98, rib)));

        // Blazing apocalyptic ceiling breach pouring golden-crimson light from surface
        float breachX = fract(0.50 - uYaw / 6.2831853);
        float dx = min(abs(vUV.x - breachX), 1.0 - abs(vUV.x - breachX)) * 1.777;
        float dy = h - 0.74;
        float bd = sqrt(dx * dx * 0.65 + dy * dy * 1.45);
        float breachCore = 1.0 - smoothstep(0.08, 0.18, bd);
        float breachHalo = exp(-bd * 3.2) * 0.88;
        // Diagonal light-ray streaks streaming down from the breach
        float ray = exp(-abs(dx - (0.74 - h) * 0.32) * 8.5) * smoothstep(0.82, 0.12, h) * 0.38;
        col += uSunColor * (breachHalo + ray) + vec3(1.0, 0.92, 0.74) * breachCore * 0.95;
    } else if (uSkyMode == 3) {
        // Chapter 6: FOURTH IMPACT — Colossal Swirling Crimson-Gold Door of Guf Sky Vortex!
        float gufX = fract(0.50 - uYaw / 6.2831853);
        float dx = min(abs(vUV.x - gufX), 1.0 - abs(vUV.x - gufX)) * 1.777;
        float dy = (h - 0.68) * 1.35;
        float r = sqrt(dx * dx + dy * dy);
        float ang = atan(dy, dx);
        // Logarithmic spinning spiral arms of the Door of Guf
        float spiral = sin(ang * 5.0 - log(max(r, 0.015)) * 10.0 - uTime * 2.2) * 0.5 + 0.5;
        float rings = sin(r * 44.0 - uTime * 3.5) * 0.5 + 0.5;
        float vortexMask = exp(-r * 2.9);
        float irisCore = 1.0 - smoothstep(0.04, 0.11, r);
        col += vec3(1.0, 0.16, 0.22) * vortexMask * (0.55 + 0.65 * spiral);
        col += vec3(1.0, 0.76, 0.24) * vortexMask * rings * 0.45;
        col += vec3(1.0, 0.96, 0.88) * irisCore * 1.1;
        // Towering glowing vertical Cross shafts piercing the crimson clouds
        float crossShaft = exp(-dx * 16.0) * smoothstep(0.76, 0.05, h) * 0.65;
        float crossBar = exp(-abs(h - 0.42) * 24.0) * exp(-dx * 4.5) * 0.55;
        col += vec3(1.0, 0.84, 0.55) * (crossShaft + crossBar);
    } else if (uSkyMode == 4) {
        // Chapter 7: ANTI-UNIVERSE (Negative Space / Golgotha Horizon) — Surreal Black-Gold-Scarlet Void!
        float gx = fract(0.50 - uYaw / 6.2831853);
        float dx = min(abs(vUV.x - gx), 1.0 - abs(vUV.x - gx)) * 1.777;
        float dy = h - 0.48;
        float r = sqrt(dx * dx + dy * dy);
        // Razor-sharp concentric Golgotha conceptual white-gold halos
        float ring1 = 1.0 - smoothstep(0.008, 0.022, abs(r - 0.22));
        float ring2 = 1.0 - smoothstep(0.008, 0.022, abs(r - 0.38));
        float ring3 = 1.0 - smoothstep(0.006, 0.018, abs(r - 0.54));
        col += vec3(1.0, 0.84, 0.34) * (ring1 + ring3 * 0.65) * 0.95;
        col += vec3(1.0, 0.22, 0.28) * ring2 * 0.85;
        // Blazing stark scarlet-white conceptual horizon rift
        float seam = exp(-abs(h - 0.18) * 18.0);
        col += vec3(1.0, 0.36, 0.26) * seam * 0.85;
        // Subtle geometric Anti-Universe celestial lattice
        vec2 gridUV = vec2(fract(vUV.x + uYaw / 6.2831853) * 28.0, h * 16.0);
        vec2 gf = abs(fract(gridUV) - 0.5);
        float gl = (1.0 - smoothstep(0.01, 0.04, min(gf.x, gf.y))) * smoothstep(0.22, 0.78, h) * 0.18;
        col += vec3(1.0, 0.72, 0.32) * gl;
    } else {
        // Chapter 1: Giant Classic EVA Sunset Sun Disc on the Tokyo-3 Horizon
        float sunX = fract(0.55 - uYaw / 6.2831853);
        float dx = min(abs(vUV.x - sunX), 1.0 - abs(vUV.x - sunX)) * 1.777;
        float dy = h - 0.26;
        float sd = sqrt(dx * dx + dy * dy);
        float sunDisc = 1.0 - smoothstep(0.075, 0.088, sd);
        float sunHalo = exp(-sd * 5.2) * 0.72;
        vec3 sunCol = mix(uSunColor, vec3(1.0, 0.25, 0.18), uBerserk * 0.6);
        col += sunCol * sunHalo + vec3(1.0, 0.96, 0.82) * sunDisc * 0.9;
    }

    FragColor = vec4(col, 1.0);
}
"""

ATFIELD_VS = """
#version 330 core
layout (location = 0) in vec2 aPos;
uniform mat4 uModel;
uniform mat4 uView;
uniform mat4 uProj;
out vec2 vLocal;

void main() {
    vLocal = aPos;
    gl_Position = uProj * uView * uModel * vec4(aPos.x, aPos.y, 0.0, 1.0);
}
"""

ATFIELD_FS = """
#version 330 core
in vec2 vLocal;
uniform float uTime;
uniform float uIntensity;
uniform float uImpact;
uniform vec3 uBaseColor;

out vec4 FragColor;

// Regular octagon signed distance in [-1, 1]
float sdOctagon(vec2 p) {
    vec2 a = abs(p);
    return max(max(a.x, a.y), (a.x + a.y) * 0.70710678);
}

void main() {
    float d = sdOctagon(vLocal);
    if (d > 1.0) discard;

    // Concentric glowing Evangelion octagonal shells
    float ringFreq = 6.5;
    float rings = abs(fract(d * ringFreq - uTime * 0.55) - 0.5);
    float ringLine = 1.0 - smoothstep(0.03, 0.11, rings);

    // Outer thick rim + crisp secondary octagons
    float outerRim = smoothstep(0.84, 0.97, d);
    float innerOct1 = 1.0 - smoothstep(0.015, 0.045, abs(d - 0.68));
    float innerOct2 = 1.0 - smoothstep(0.015, 0.045, abs(d - 0.36));

    // Radial spokes at 45-degree intervals
    float angle = atan(vLocal.y, vLocal.x);
    float spoke = abs(sin(angle * 4.0));
    float spokeLine = (1.0 - smoothstep(0.02, 0.07, spoke)) * 0.35;

    // Subtle hexagonal/grid micro-shimmer
    vec2 g = abs(fract(vLocal * 10.0) - 0.5);
    float grid = (1.0 - smoothstep(0.02, 0.08, min(g.x, g.y))) * 0.18;

    // Impact ripple wave
    float ripple = (1.0 - smoothstep(0.02, 0.14, abs(d - (1.0 - uImpact)))) * uImpact * 1.4;

    float glow = outerRim * 1.15 + ringLine * 0.65 + innerOct1 * 0.75 + innerOct2 * 0.6 + spokeLine + grid + ripple;
    float fill = (0.14 + 0.18 * (1.0 - d)) + glow * 0.65;

    vec3 col = mix(uBaseColor, vec3(1.0, 0.96, 0.78), clamp(glow * 0.55 + uImpact * 0.4, 0.0, 1.0));
    float alpha = clamp(fill * uIntensity, 0.0, 0.95);
    FragColor = vec4(col, alpha);
}
"""

FX_VS = """
#version 330 core
layout (location = 0) in vec3 aPos;
layout (location = 1) in vec3 aNormal;
layout (location = 2) in vec3 aColor;
layout (location = 3) in vec3 aSmoothNormal;

uniform mat4 uModel;
uniform mat4 uView;
uniform mat4 uProj;

out vec3 vNormal;
out vec3 vWorldPos;
out vec3 vColor;

void main() {
    vec4 wp = uModel * vec4(aPos, 1.0);
    vWorldPos = wp.xyz;
    vNormal = normalize(mat3(uModel) * aNormal);
    vColor = aColor;
    gl_Position = uProj * uView * wp;
}
"""

FX_FS = """
#version 330 core
in vec3 vNormal;
in vec3 vWorldPos;
in vec3 vColor;

uniform vec3 uCameraPos;
uniform vec4 uFxColor;

out vec4 FragColor;

void main() {
    vec3 N = normalize(vNormal);
    vec3 V = normalize(uCameraPos - vWorldPos);
    float core = pow(max(abs(dot(N, V)), 0.0), 0.7);
    vec3 col = mix(uFxColor.rgb, vec3(1.0, 0.98, 0.92), core * 0.55);
    FragColor = vec4(col, uFxColor.a * (0.45 + 0.55 * core));
}
"""

LINE_VS = """
#version 330 core
layout (location = 0) in vec3 aPos;
uniform mat4 uView;
uniform mat4 uProj;
void main() {
    gl_Position = uProj * uView * vec4(aPos, 1.0);
}
"""

LINE_FS = """
#version 330 core
uniform vec4 uColor;
out vec4 FragColor;
void main() {
    FragColor = uColor;
}
"""

OVERLAY_VS = """
#version 330 core
layout (location = 0) in vec2 aPos;
out vec2 vUV;
void main() {
    vUV = vec2(aPos.x * 0.5 + 0.5, 0.5 - aPos.y * 0.5);
    gl_Position = vec4(aPos, 0.0, 1.0);
}
"""

OVERLAY_FS = """
#version 330 core
in vec2 vUV;
uniform sampler2D uTex;
out vec4 FragColor;
void main() {
    FragColor = texture(uTex, vUV);
}
"""

SHADOW_VS = """
#version 330 core
layout (location = 0) in vec2 aPos;
uniform mat4 uView;
uniform mat4 uProj;
uniform vec3 uCenter;
uniform float uRadius;
out vec2 vLocal;
void main() {
    vLocal = aPos;
    vec3 wp = vec3(uCenter.x + aPos.x * uRadius, uCenter.y, uCenter.z + aPos.y * uRadius);
    gl_Position = uProj * uView * vec4(wp, 1.0);
}
"""

SHADOW_FS = """
#version 330 core
in vec2 vLocal;
uniform float uAlpha;
out vec4 FragColor;
void main() {
    float r2 = dot(vLocal, vLocal);
    if (r2 > 1.0) discard;
    float soft = pow(1.0 - r2, 1.85);
    FragColor = vec4(0.03, 0.015, 0.08, soft * uAlpha);
}
"""

POST_VS = """
#version 330 core
layout (location = 0) in vec2 aPos;
out vec2 vUV;
void main() {
    vUV = aPos * 0.5 + 0.5;
    gl_Position = vec4(aPos, 0.0, 1.0);
}
"""

BLOOM_EXTRACT_FS = """
#version 330 core
in vec2 vUV;
uniform sampler2D uScene;
out vec4 FragColor;
void main() {
    vec3 c = texture(uScene, vUV).rgb;
    float peak = max(c.r, max(c.g, c.b));
    float luma = dot(c, vec3(0.299, 0.587, 0.114));
    float bright = max(peak * 0.65 + luma * 0.35 - 0.72, 0.0);
    vec3 outCol = c * smoothstep(0.0, 0.28, bright) * 1.35;
    FragColor = vec4(outCol, 1.0);
}
"""

BLOOM_BLUR_FS = """
#version 330 core
in vec2 vUV;
uniform sampler2D uTex;
uniform vec2 uDir;
out vec4 FragColor;
void main() {
    float w0 = 0.227027;
    float w1 = 0.194595;
    float w2 = 0.121622;
    float w3 = 0.054054;
    float w4 = 0.016216;
    vec3 res = texture(uTex, vUV).rgb * w0;
    res += (texture(uTex, vUV + uDir * 1.2).rgb + texture(uTex, vUV - uDir * 1.2).rgb) * w1;
    res += (texture(uTex, vUV + uDir * 2.6).rgb + texture(uTex, vUV - uDir * 2.6).rgb) * w2;
    res += (texture(uTex, vUV + uDir * 4.2).rgb + texture(uTex, vUV - uDir * 4.2).rgb) * w3;
    res += (texture(uTex, vUV + uDir * 6.0).rgb + texture(uTex, vUV - uDir * 6.0).rgb) * w4;
    FragColor = vec4(res, 1.0);
}
"""

BLOOM_COMP_FS = """
#version 330 core
in vec2 vUV;
uniform sampler2D uScene;
uniform sampler2D uBloom;
uniform float uStrength;
out vec4 FragColor;
void main() {
    vec3 base = texture(uScene, vUV).rgb;
    vec3 glow = texture(uBloom, vUV).rgb * uStrength;
    vec3 col = base + glow;
    // Soft anime highlight shoulder prevents flat clipping while keeping vivid cel colors!
    col = col / (vec3(1.0) + max(col - vec3(0.92), vec3(0.0)) * 0.55);
    FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""


def _compile_shader(src: str, shader_type: int) -> int:
    sid = glCreateShader(shader_type)
    glShaderSource(sid, src)
    glCompileShader(sid)
    if not glGetShaderiv(sid, GL_COMPILE_STATUS):
        err = glGetShaderInfoLog(sid).decode("utf-8", errors="ignore")
        raise RuntimeError(f"Shader compile error:\n{err}")
    return sid


def _link_program(vs_src: str, fs_src: str) -> int:
    vs = _compile_shader(vs_src, GL_VERTEX_SHADER)
    fs = _compile_shader(fs_src, GL_FRAGMENT_SHADER)
    pid = glCreateProgram()
    glAttachShader(pid, vs)
    glAttachShader(pid, fs)
    glLinkProgram(pid)
    if not glGetProgramiv(pid, GL_LINK_STATUS):
        err = glGetProgramInfoLog(pid).decode("utf-8", errors="ignore")
        raise RuntimeError(f"Program link error:\n{err}")
    glDeleteShader(vs)
    glDeleteShader(fs)
    return pid


class Mesh:
    """Static or GPU-skinned VAO/VBO mesh with optional texture and per-vertex 4-bone weights."""

    def __init__(
        self,
        positions: np.ndarray,
        normals: np.ndarray,
        colors: np.ndarray,
        uvs: np.ndarray | None = None,
        texture_id: int | None = None,
        pre_smooth: bool = False,
        bone_ids: np.ndarray | None = None,
        bone_weights: np.ndarray | None = None,
    ):
        pos = np.asarray(positions, dtype=np.float32).reshape(-1, 3)
        nrm = np.asarray(normals, dtype=np.float32).reshape(-1, 3)
        col = np.asarray(colors, dtype=np.float32).reshape(-1, 3)
        if uvs is None:
            uv = np.zeros((len(pos), 2), dtype=np.float32)
        else:
            uv = np.asarray(uvs, dtype=np.float32).reshape(-1, 2)
        self.vertex_count = len(pos)
        self.texture_id = texture_id
        self.is_skinned = bone_ids is not None and bone_weights is not None

        if pre_smooth:
            smooth = nrm
        else:
            q = np.round(pos * 500.0).astype(np.int64)
            _, inv = np.unique(q, axis=0, return_inverse=True)
            n_unique = int(inv.max()) + 1 if len(inv) else 0
            acc = np.zeros((n_unique, 3), dtype=np.float32)
            np.add.at(acc, inv, nrm)
            ln = np.linalg.norm(acc, axis=1, keepdims=True)
            acc = np.where(ln > 1e-6, acc / np.maximum(ln, 1e-6), np.array([0.0, 1.0, 0.0], dtype=np.float32))
            smooth = acc[inv]

        interleaved = np.hstack([pos, nrm, col, smooth, uv]).astype(np.float32)

        self.vao = glGenVertexArrays(1)
        self.vbo = glGenBuffers(1)
        self.bone_vbo = None
        self.weight_vbo = None

        glBindVertexArray(self.vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        glBufferData(GL_ARRAY_BUFFER, interleaved.nbytes, interleaved, GL_STATIC_DRAW)

        stride = 14 * 4  # 14 floats per vertex
        for loc, comps, offset_floats in ((0, 3, 0), (1, 3, 3), (2, 3, 6), (3, 3, 9), (4, 2, 12)):
            glEnableVertexAttribArray(loc)
            glVertexAttribPointer(
                loc, comps, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(offset_floats * 4)
            )

        if self.is_skinned:
            bids = np.asarray(bone_ids, dtype=np.int32).reshape(-1, 4)
            bwts = np.asarray(bone_weights, dtype=np.float32).reshape(-1, 4)
            self.bone_vbo = glGenBuffers(1)
            glBindBuffer(GL_ARRAY_BUFFER, self.bone_vbo)
            glBufferData(GL_ARRAY_BUFFER, bids.nbytes, bids, GL_STATIC_DRAW)
            glEnableVertexAttribArray(5)
            glVertexAttribIPointer(5, 4, GL_INT, 16, ctypes.c_void_p(0))

            self.weight_vbo = glGenBuffers(1)
            glBindBuffer(GL_ARRAY_BUFFER, self.weight_vbo)
            glBufferData(GL_ARRAY_BUFFER, bwts.nbytes, bwts, GL_STATIC_DRAW)
            glEnableVertexAttribArray(6)
            glVertexAttribPointer(6, 4, GL_FLOAT, GL_FALSE, 16, ctypes.c_void_p(0))

        glBindVertexArray(0)

    def draw(self) -> None:
        glBindVertexArray(self.vao)
        glDrawArrays(GL_TRIANGLES, 0, self.vertex_count)

    def destroy(self) -> None:
        glDeleteBuffers(1, [self.vbo])
        if self.bone_vbo is not None:
            glDeleteBuffers(1, [self.bone_vbo])
        if self.weight_vbo is not None:
            glDeleteBuffers(1, [self.weight_vbo])
        glDeleteVertexArrays(1, [self.vao])


class Renderer3D:
    """Hardware-accelerated cel-shaded OpenGL 3D renderer + Pygame 2D HUD compositor."""

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.viewport_w = width
        self.viewport_h = height

        glViewport(0, 0, width, height)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glEnable(GL_CULL_FACE)
        glCullFace(GL_BACK)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

        self.cel_prog = _link_program(CEL_VS, CEL_FS)
        self.outline_prog = _link_program(OUTLINE_VS, OUTLINE_FS)
        self.sky_prog = _link_program(SKY_VS, SKY_FS)
        self.atfield_prog = _link_program(ATFIELD_VS, ATFIELD_FS)
        self.fx_prog = _link_program(FX_VS, FX_FS)
        self.line_prog = _link_program(LINE_VS, LINE_FS)
        self.overlay_prog = _link_program(OVERLAY_VS, OVERLAY_FS)
        self.shadow_prog = _link_program(SHADOW_VS, SHADOW_FS)
        self.bloom_ext_prog = _link_program(POST_VS, BLOOM_EXTRACT_FS)
        self.bloom_blur_prog = _link_program(POST_VS, BLOOM_BLUR_FS)
        self.bloom_comp_prog = _link_program(POST_VS, BLOOM_COMP_FS)

        # Cache uniform locations
        self._u_cel = {
            k: glGetUniformLocation(self.cel_prog, k)
            for k in (
                "uModel", "uView", "uProj", "uLightDir", "uCameraPos",
                "uColorTint", "uEmissive", "uFogColor", "uFogDensity", "uRimColor", "uShadowTint",
                "uBerserk", "uAlpha", "uUseTex", "uDiffuseTex", "uSkinned", "uBones",
            )
        }
        self._u_out = {
            k: glGetUniformLocation(self.outline_prog, k)
            for k in ("uModel", "uView", "uProj", "uOutlineWidth", "uOutlineColor", "uSkinned", "uBones")
        }
        self._u_sky = {
            k: glGetUniformLocation(self.sky_prog, k)
            for k in ("uZenith", "uMid", "uHorizon", "uCloudColor", "uSunColor", "uSkyMode", "uYaw", "uPitch", "uTime", "uBerserk")
        }
        self._u_at = {
            k: glGetUniformLocation(self.atfield_prog, k)
            for k in ("uModel", "uView", "uProj", "uTime", "uIntensity", "uImpact", "uBaseColor")
        }
        self._u_fx = {
            k: glGetUniformLocation(self.fx_prog, k)
            for k in ("uModel", "uView", "uProj", "uCameraPos", "uFxColor")
        }
        self._u_line = {
            k: glGetUniformLocation(self.line_prog, k)
            for k in ("uView", "uProj", "uColor")
        }
        self._u_ov = {"uTex": glGetUniformLocation(self.overlay_prog, "uTex")}
        self._u_sh = {
            k: glGetUniformLocation(self.shadow_prog, k)
            for k in ("uView", "uProj", "uCenter", "uRadius", "uAlpha")
        }
        self._u_bext = {"uScene": glGetUniformLocation(self.bloom_ext_prog, "uScene")}
        self._u_bblur = {
            "uTex": glGetUniformLocation(self.bloom_blur_prog, "uTex"),
            "uDir": glGetUniformLocation(self.bloom_blur_prog, "uDir"),
        }
        self._u_bcomp = {
            "uScene": glGetUniformLocation(self.bloom_comp_prog, "uScene"),
            "uBloom": glGetUniformLocation(self.bloom_comp_prog, "uBloom"),
            "uStrength": glGetUniformLocation(self.bloom_comp_prog, "uStrength"),
        }

        # Fullscreen / unit quad VAO (positions -1..1)
        quad_verts = np.array([-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0], dtype=np.float32)
        self.quad_vao = glGenVertexArrays(1)
        self.quad_vbo = glGenBuffers(1)
        glBindVertexArray(self.quad_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.quad_vbo)
        glBufferData(GL_ARRAY_BUFFER, quad_verts.nbytes, quad_verts, GL_STATIC_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 8, ctypes.c_void_p(0))
        glBindVertexArray(0)

        # Dynamic 3D line strip buffer (Umbilical Cable, laser sightlines, lightning)
        self.line_vao = glGenVertexArrays(1)
        self.line_vbo = glGenBuffers(1)
        glBindVertexArray(self.line_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.line_vbo)
        glBufferData(GL_ARRAY_BUFFER, 256 * 3 * 4, None, GL_STREAM_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 12, ctypes.c_void_p(0))
        glBindVertexArray(0)

        # Persistent 2D RGBA texture for Pygame HUD & Galgame overlay
        self.overlay_tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self.overlay_tex)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glTexImage2D(
            GL_TEXTURE_2D, 0, GL_RGBA, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE, None
        )
        glBindTexture(GL_TEXTURE_2D, 0)

        self.light_dir = normalize(np.array(SUN_DIR, dtype=np.float32))
        self.fog_color = (FOG_COLOR[0], FOG_COLOR[1], FOG_COLOR[2])
        self.rim_color = (1.0, 0.54, 0.22)
        self.shadow_tint = (0.44, 0.36, 0.52)
        self.view = np.identity(4, dtype=np.float32)
        self.proj = np.identity(4, dtype=np.float32)
        self.cam_pos = np.array([0.0, 10.0, 20.0], dtype=np.float32)
        self.berserk_factor = 0.0

        # Real-time Post-Processing Bloom FBO + Soft Contact Shadow settings!
        self.bloom_enabled = True
        self.bloom_strength = 0.48
        self.shadows_enabled = True
        self._in_3d_frame = False
        self._fbo_ok = False
        self._fbo_w = 0
        self._fbo_h = 0
        self.scene_fbo = 0
        self.scene_tex = 0
        self.scene_rbo = 0
        self.bloom_fbo_a = 0
        self.bloom_tex_a = 0
        self.bloom_fbo_b = 0
        self.bloom_tex_b = 0
        self._init_post_fbos(width, height)

    def _destroy_post_fbos(self) -> None:
        for f in (self.scene_fbo, self.bloom_fbo_a, self.bloom_fbo_b):
            if f:
                glDeleteFramebuffers(1, [f])
        for t in (self.scene_tex, self.bloom_tex_a, self.bloom_tex_b):
            if t:
                glDeleteTextures(1, [t])
        if self.scene_rbo:
            glDeleteRenderbuffers(1, [self.scene_rbo])
        self.scene_fbo = self.bloom_fbo_a = self.bloom_fbo_b = 0
        self.scene_tex = self.bloom_tex_a = self.bloom_tex_b = 0
        self.scene_rbo = 0
        self._fbo_ok = False

    def _make_color_fbo(self, w: int, h: int, with_depth: bool = False) -> tuple[int, int, int]:
        fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, fbo)
        tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, tex)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, None)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0)
        rbo = 0
        if with_depth:
            rbo = glGenRenderbuffers(1)
            glBindRenderbuffer(GL_RENDERBUFFER, rbo)
            glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, w, h)
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, rbo)
        ok = (glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        if not ok:
            return 0, 0, 0
        return int(fbo), int(tex), int(rbo)

    def _init_post_fbos(self, w: int, h: int) -> None:
        w = max(16, int(w))
        h = max(16, int(h))
        if self._fbo_ok and w == self._fbo_w and h == self._fbo_h:
            return
        self._destroy_post_fbos()
        try:
            bw, bh = max(8, w // 4), max(8, h // 4)
            self.scene_fbo, self.scene_tex, self.scene_rbo = self._make_color_fbo(w, h, with_depth=True)
            self.bloom_fbo_a, self.bloom_tex_a, _ = self._make_color_fbo(bw, bh, with_depth=False)
            self.bloom_fbo_b, self.bloom_tex_b, _ = self._make_color_fbo(bw, bh, with_depth=False)
            self._fbo_ok = bool(self.scene_fbo and self.bloom_fbo_a and self.bloom_fbo_b)
            self._fbo_w, self._fbo_h = w, h
        except Exception:
            self._destroy_post_fbos()

    def _resolve_bloom_to_screen(self) -> None:
        """Execute 2-pass separable Gaussian Bloom and composite final HDR-glow 3D frame onto screen FBO 0."""
        if not (self._in_3d_frame and self._fbo_ok and self.bloom_enabled):
            glBindFramebuffer(GL_FRAMEBUFFER, 0)
            self._in_3d_frame = False
            return
        bw, bh = max(8, self._fbo_w // 4), max(8, self._fbo_h // 4)
        glDisable(GL_DEPTH_TEST)
        glDepthMask(GL_FALSE)
        glDisable(GL_CULL_FACE)
        glDisable(GL_BLEND)
        glBindVertexArray(self.quad_vao)

        # Pass 1: Bright highlight extraction -> bloom_fbo_a
        glBindFramebuffer(GL_FRAMEBUFFER, self.bloom_fbo_a)
        glViewport(0, 0, bw, bh)
        glUseProgram(self.bloom_ext_prog)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.scene_tex)
        glUniform1i(self._u_bext["uScene"], 0)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)

        # Pass 2: Horizontal Gaussian Blur -> bloom_fbo_b
        glBindFramebuffer(GL_FRAMEBUFFER, self.bloom_fbo_b)
        glUseProgram(self.bloom_blur_prog)
        glBindTexture(GL_TEXTURE_2D, self.bloom_tex_a)
        glUniform1i(self._u_bblur["uTex"], 0)
        glUniform2f(self._u_bblur["uDir"], 1.0 / bw, 0.0)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)

        # Pass 3: Vertical Gaussian Blur -> bloom_fbo_a
        glBindFramebuffer(GL_FRAMEBUFFER, self.bloom_fbo_a)
        glBindTexture(GL_TEXTURE_2D, self.bloom_tex_b)
        glUniform2f(self._u_bblur["uDir"], 0.0, 1.0 / bh)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)

        # Pass 4: Composite sharp 3D scene + lush Bloom glow onto default screen framebuffer 0!
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self.viewport_w, self.viewport_h)
        glUseProgram(self.bloom_comp_prog)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.scene_tex)
        glUniform1i(self._u_bcomp["uScene"], 0)
        glActiveTexture(GL_TEXTURE1)
        glBindTexture(GL_TEXTURE_2D, self.bloom_tex_a)
        glUniform1i(self._u_bcomp["uBloom"], 1)
        glUniform1f(self._u_bcomp["uStrength"], self.bloom_strength)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glEnable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)
        glDepthMask(GL_TRUE)
        glEnable(GL_CULL_FACE)
        self._in_3d_frame = False

    def begin_frame(
        self,
        view: np.ndarray,
        proj: np.ndarray,
        cam_pos: np.ndarray,
        cam_yaw: float,
        cam_pitch: float,
        elapsed: float,
        berserk: float = 0.0,
        atmosphere: dict | None = None,
    ) -> None:
        self.view = view
        self.proj = proj
        self.cam_pos = cam_pos
        self.berserk_factor = berserk

        atm = atmosphere or {}
        sky_zenith = atm.get("sky_zenith", SKY_ZENITH)
        sky_mid = atm.get("sky_mid", SKY_MID)
        sky_horizon = atm.get("sky_horizon", SKY_HORIZON)
        cloud_color = atm.get("cloud_color", (1.0, 0.62, 0.32))
        sun_color = atm.get("sun_color", (1.0, 0.88, 0.55))
        sky_mode = int(atm.get("sky_mode", 0))
        self.fog_color = atm.get("fog_color", (FOG_COLOR[0], FOG_COLOR[1], FOG_COLOR[2]))
        self.rim_color = atm.get("rim_color", (1.0, 0.54, 0.22))
        self.shadow_tint = atm.get("shadow_tint", (0.44, 0.36, 0.52))
        sun_dir = atm.get("sun_dir", SUN_DIR)
        self.light_dir = normalize(np.array(sun_dir, dtype=np.float32))

        if self.bloom_enabled and self._fbo_ok:
            glBindFramebuffer(GL_FRAMEBUFFER, self.scene_fbo)
            self._in_3d_frame = True
        else:
            glBindFramebuffer(GL_FRAMEBUFFER, 0)
            self._in_3d_frame = False

        glViewport(0, 0, self.viewport_w, self.viewport_h)
        glClearColor(0.04, 0.03, 0.06, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

        # Draw chapter-specific Evangelion sky dome behind everything
        glDisable(GL_DEPTH_TEST)
        glDepthMask(GL_FALSE)
        glDisable(GL_CULL_FACE)
        glUseProgram(self.sky_prog)
        glUniform3f(self._u_sky["uZenith"], *sky_zenith)
        glUniform3f(self._u_sky["uMid"], *sky_mid)
        glUniform3f(self._u_sky["uHorizon"], *sky_horizon)
        glUniform3f(self._u_sky["uCloudColor"], *cloud_color)
        glUniform3f(self._u_sky["uSunColor"], *sun_color)
        glUniform1i(self._u_sky["uSkyMode"], sky_mode)
        glUniform1f(self._u_sky["uYaw"], cam_yaw)
        glUniform1f(self._u_sky["uPitch"], cam_pitch)
        glUniform1f(self._u_sky["uTime"], elapsed)
        glUniform1f(self._u_sky["uBerserk"], berserk)
        glBindVertexArray(self.quad_vao)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)

        glEnable(GL_DEPTH_TEST)
        glDepthMask(GL_TRUE)
        glEnable(GL_CULL_FACE)
        glCullFace(GL_BACK)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def set_viewport(self, w: int, h: int) -> None:
        self.viewport_w = max(1, int(w))
        self.viewport_h = max(1, int(h))
        self._init_post_fbos(self.viewport_w, self.viewport_h)
        glViewport(0, 0, self.viewport_w, self.viewport_h)

    def clear_2d_only(self) -> None:
        self._in_3d_frame = False
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self.viewport_w, self.viewport_h)
        glClearColor(0.02, 0.02, 0.04, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

    def draw_ground_shadow(
        self,
        x: float,
        z: float,
        radius: float,
        alpha: float = 0.52,
        y: float = 0.09,
    ) -> None:
        """Render soft radial anime contact shadow directly on the street beneath EVAs & Angels."""
        if not self.shadows_enabled or radius <= 0.1 or alpha <= 0.01:
            return
        glDepthMask(GL_FALSE)
        glDisable(GL_CULL_FACE)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glUseProgram(self.shadow_prog)
        glUniformMatrix4fv(self._u_sh["uView"], 1, GL_TRUE, self.view)
        glUniformMatrix4fv(self._u_sh["uProj"], 1, GL_TRUE, self.proj)
        glUniform3f(self._u_sh["uCenter"], float(x), float(y), float(z))
        glUniform1f(self._u_sh["uRadius"], float(radius))
        glUniform1f(self._u_sh["uAlpha"], float(alpha))
        glBindVertexArray(self.quad_vao)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        glEnable(GL_CULL_FACE)
        glDepthMask(GL_TRUE)

    def draw_cel_mesh(
        self,
        mesh: Mesh,
        model: np.ndarray,
        tint=(1.0, 1.0, 1.0),
        emissive: float = 0.0,
        outline_width: float = 0.09,
        outline_color=(0.04, 0.02, 0.06),
        fog_density: float = 0.0042,
        alpha: float = 1.0,
        bone_mats: np.ndarray | None = None,
    ) -> None:
        use_skin = 1 if (mesh.is_skinned and bone_mats is not None) else 0
        # 1) Inverted-hull black ink outline pass (supports GPU skeletal skinning!)
        if outline_width > 0.0 and alpha >= 0.99:
            glCullFace(GL_FRONT)
            glUseProgram(self.outline_prog)
            glUniformMatrix4fv(self._u_out["uModel"], 1, GL_TRUE, model)
            glUniformMatrix4fv(self._u_out["uView"], 1, GL_TRUE, self.view)
            glUniformMatrix4fv(self._u_out["uProj"], 1, GL_TRUE, self.proj)
            glUniform1f(self._u_out["uOutlineWidth"], outline_width)
            glUniform3f(self._u_out["uOutlineColor"], *outline_color)
            glUniform1i(self._u_out["uSkinned"], use_skin)
            if use_skin:
                glUniformMatrix4fv(self._u_out["uBones"], len(bone_mats), GL_TRUE, bone_mats)
            mesh.draw()
            glCullFace(GL_BACK)

        # 2) Cel-shaded main pass (supports vertex-color, UV-textured & GPU-skinned high-poly meshes)
        glUseProgram(self.cel_prog)
        glUniformMatrix4fv(self._u_cel["uModel"], 1, GL_TRUE, model)
        glUniformMatrix4fv(self._u_cel["uView"], 1, GL_TRUE, self.view)
        glUniformMatrix4fv(self._u_cel["uProj"], 1, GL_TRUE, self.proj)
        glUniform3f(self._u_cel["uLightDir"], *self.light_dir)
        glUniform3f(self._u_cel["uCameraPos"], *self.cam_pos)
        glUniform3f(self._u_cel["uColorTint"], *tint)
        glUniform1f(self._u_cel["uEmissive"], emissive)
        glUniform3f(self._u_cel["uFogColor"], *self.fog_color)
        glUniform1f(self._u_cel["uFogDensity"], fog_density)
        glUniform3f(self._u_cel["uRimColor"], *self.rim_color)
        glUniform3f(self._u_cel["uShadowTint"], *self.shadow_tint)
        glUniform1f(self._u_cel["uBerserk"], self.berserk_factor)
        glUniform1f(self._u_cel["uAlpha"], alpha)
        glUniform1i(self._u_cel["uSkinned"], use_skin)
        if use_skin:
            glUniformMatrix4fv(self._u_cel["uBones"], len(bone_mats), GL_TRUE, bone_mats)
        if mesh.texture_id is not None:
            glActiveTexture(GL_TEXTURE0)
            glBindTexture(GL_TEXTURE_2D, mesh.texture_id)
            glUniform1i(self._u_cel["uDiffuseTex"], 0)
            glUniform1i(self._u_cel["uUseTex"], 1)
        else:
            glUniform1i(self._u_cel["uUseTex"], 0)
        mesh.draw()
        if mesh.texture_id is not None:
            glBindTexture(GL_TEXTURE_2D, 0)

    def draw_at_field(
        self,
        model: np.ndarray,
        elapsed: float,
        intensity: float = 1.0,
        impact: float = 0.0,
        color=(1.0, 0.52, 0.08),
    ) -> None:
        glDepthMask(GL_FALSE)
        glDisable(GL_CULL_FACE)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE)
        glUseProgram(self.atfield_prog)
        glUniformMatrix4fv(self._u_at["uModel"], 1, GL_TRUE, model)
        glUniformMatrix4fv(self._u_at["uView"], 1, GL_TRUE, self.view)
        glUniformMatrix4fv(self._u_at["uProj"], 1, GL_TRUE, self.proj)
        glUniform1f(self._u_at["uTime"], elapsed)
        glUniform1f(self._u_at["uIntensity"], intensity)
        glUniform1f(self._u_at["uImpact"], impact)
        glUniform3f(self._u_at["uBaseColor"], *color)
        glBindVertexArray(self.quad_vao)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_CULL_FACE)
        glDepthMask(GL_TRUE)

    def draw_fx_mesh(
        self,
        mesh: Mesh,
        model: np.ndarray,
        color=(1.0, 0.35, 0.25, 0.85),
        additive: bool = True,
    ) -> None:
        glDepthMask(GL_FALSE)
        glDisable(GL_CULL_FACE)
        if additive:
            glBlendFunc(GL_SRC_ALPHA, GL_ONE)
        else:
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glUseProgram(self.fx_prog)
        glUniformMatrix4fv(self._u_fx["uModel"], 1, GL_TRUE, model)
        glUniformMatrix4fv(self._u_fx["uView"], 1, GL_TRUE, self.view)
        glUniformMatrix4fv(self._u_fx["uProj"], 1, GL_TRUE, self.proj)
        glUniform3f(self._u_fx["uCameraPos"], *self.cam_pos)
        glUniform4f(self._u_fx["uFxColor"], *color)
        mesh.draw()
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_CULL_FACE)
        glDepthMask(GL_TRUE)

    def draw_line_strip(self, points: np.ndarray, color=(1.0, 0.45, 0.08, 1.0), width: float = 3.0) -> None:
        pts = np.asarray(points, dtype=np.float32).reshape(-1, 3)
        if len(pts) < 2:
            return
        glUseProgram(self.line_prog)
        glUniformMatrix4fv(self._u_line["uView"], 1, GL_TRUE, self.view)
        glUniformMatrix4fv(self._u_line["uProj"], 1, GL_TRUE, self.proj)
        glUniform4f(self._u_line["uColor"], *color)
        glLineWidth(width)
        glBindVertexArray(self.line_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.line_vbo)
        glBufferData(GL_ARRAY_BUFFER, pts.nbytes, pts, GL_STREAM_DRAW)
        glDrawArrays(GL_LINE_STRIP, 0, len(pts))
        glLineWidth(1.0)

    def draw_lines(self, points: np.ndarray, color=(1.0, 0.2, 0.2, 0.9), width: float = 2.0) -> None:
        pts = np.asarray(points, dtype=np.float32).reshape(-1, 3)
        if len(pts) < 2:
            return
        glUseProgram(self.line_prog)
        glUniformMatrix4fv(self._u_line["uView"], 1, GL_TRUE, self.view)
        glUniformMatrix4fv(self._u_line["uProj"], 1, GL_TRUE, self.proj)
        glUniform4f(self._u_line["uColor"], *color)
        glLineWidth(width)
        glBindVertexArray(self.line_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.line_vbo)
        glBufferData(GL_ARRAY_BUFFER, pts.nbytes, pts, GL_STREAM_DRAW)
        glDrawArrays(GL_LINES, 0, len(pts))
        glLineWidth(1.0)

    def draw_overlay_surface(self, surface: pygame.Surface) -> None:
        """Resolve 3D FBO Bloom (if active), then upload crisp 2D Pygame RGBA HUD onto screen FBO 0."""
        self._resolve_bloom_to_screen()
        raw = pygame.image.tobytes(surface, "RGBA", False)
        glDisable(GL_DEPTH_TEST)
        glDepthMask(GL_FALSE)
        glDisable(GL_CULL_FACE)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.overlay_tex)
        glTexSubImage2D(
            GL_TEXTURE_2D, 0, 0, 0, self.width, self.height, GL_RGBA, GL_UNSIGNED_BYTE, raw
        )

        glUseProgram(self.overlay_prog)
        glUniform1i(self._u_ov["uTex"], 0)
        glBindVertexArray(self.quad_vao)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)

        glBindTexture(GL_TEXTURE_2D, 0)
        glEnable(GL_DEPTH_TEST)
        glDepthMask(GL_TRUE)
        glEnable(GL_CULL_FACE)
