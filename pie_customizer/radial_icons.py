"""Offline Blender icons for the GPU overlay, without adding scene datablocks."""

from pathlib import Path
from zipfile import ZipFile

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import runtime


ICON_SIZE = 16
ICON_SPACING = 22
BUNDLE = Path(__file__).with_name("icons") / "blender_icons.bin"


def _shader(textured):
    interface = gpu.types.GPUStageInterfaceInfo("pc_icon_interface")
    interface.smooth("VEC2" if textured else "VEC4", "value")
    info = gpu.types.GPUShaderCreateInfo()
    info.push_constant("MAT4", "ModelViewProjectionMatrix")
    info.push_constant("VEC4", "tint")
    info.vertex_in(0, "VEC2", "pos")
    info.vertex_in(1, "VEC2" if textured else "VEC4", "attribute")
    info.vertex_out(interface)
    info.fragment_out(0, "VEC4", "fragColor")
    if textured:
        info.sampler(0, "FLOAT_2D", "icon_texture")
    info.vertex_source("void main() { value = attribute; "
                       "gl_Position = ModelViewProjectionMatrix * vec4(pos, 0.0, 1.0); }")
    info.fragment_source("void main() { fragColor = " +
                         ("texture(icon_texture, value)" if textured else "value") + " * tint; }")
    return gpu.shader.create_from_info(info)


def _tool_geometry(name):
    name = runtime.normalize_tool_icon_name(name)
    if not name:
        return None
    directory = bpy.utils.system_resource("DATAFILES", path="icons")
    if not directory:
        return None
    try:
        data = (Path(directory) / f"{name}.dat").read_bytes()
    except OSError:
        return None
    if (len(data) < 8 or data[:4] != b"VCO\x00" or not data[4] or not data[5]
            or (len(data) - 8) % 18):
        return None
    count = (len(data) - 8) // 6
    coordinates = data[8:8 + count * 2]
    colors = data[8 + count * 2:]
    if not count:
        return None
    return (
        [(coordinates[i] / data[4], coordinates[i + 1] / data[5])
         for i in range(0, len(coordinates), 2)],
        [tuple(c / 255 for c in colors[i:i + 4]) for i in range(0, len(colors), 4)],
    )


class IconRenderer:
    """Each open menu owns its textures and releases them when it closes."""

    def __init__(self):
        self._textures = {}
        self._image_shader = _shader(True)
        self._geometry_shader = _shader(False)

    def prepare(self, icon, tool_icon, rectangle, scale):
        left, bottom, _right, top = rectangle
        size = ICON_SIZE * scale
        x, y = left + 8 * scale, (bottom + top - size) / 2
        geometry = _tool_geometry(tool_icon)
        if geometry:
            coordinates, colors = geometry
            batch = batch_for_shader(self._geometry_shader, "TRIS", {
                "pos": [(x + px * size, y + py * size) for px, py in coordinates],
                "attribute": colors,
            })
            return (self._geometry_shader, batch, None)
        icon = runtime.safe_icon(icon)
        if icon == "NONE":
            return None
        if icon not in self._textures:
            try:
                with ZipFile(BUNDLE) as archive:
                    name = f"{icon.lower()}.rgba"
                    if name not in archive.namelist():
                        name = "question.rgba"
                    pixels = archive.read(name)
                if len(pixels) != 64 * 64 * 4:
                    return None
                # SVG raster rows start at the top; the shader flips the UVs.
                buffer = gpu.types.Buffer("FLOAT", len(pixels), [c / 255 for c in pixels])
                texture = gpu.types.GPUTexture((64, 64), format="RGBA8", data=buffer)
                if hasattr(texture, "filter_mode"):
                    texture.filter_mode(True)
                self._textures[icon] = texture
            except (OSError, KeyError, ValueError):
                return None
        batch = batch_for_shader(self._image_shader, "TRI_FAN", {
            "pos": ((x, y), (x + size, y), (x + size, y + size), (x, y + size)),
            "attribute": ((0, 1), (1, 1), (1, 0), (0, 0)),
        })
        return (self._image_shader, batch, self._textures[icon])

    @staticmethod
    def draw(icon, color):
        if icon is None:
            return
        shader, batch, texture = icon
        gpu.state.blend_set("ALPHA")
        shader.bind()
        shader.uniform_float("tint", color)
        if texture is not None:
            shader.uniform_sampler("icon_texture", texture)
        batch.draw(shader)

    def clear(self):
        self._textures.clear()
