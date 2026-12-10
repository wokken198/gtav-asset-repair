# Copyright (c) 2026 wokken198
# MIT licensed: see LICENSE.

"""Built-in base fragment mesh used to repair yfts whose geometry is empty.

Every retail ped ``.yft`` carries the same 25-vertex / 96-index base mesh (a
4x4 palette block, all vertices bound to bone 0), and a modded fragment that
lost its vertex declaration can be rebuilt by filling in this mesh while
keeping its own skeleton.  The blob below is a compact little-endian dump of
the channels; :func:`decode` turns it back into the field values a mesh object
expects.
"""
import base64
import struct
from types import SimpleNamespace

_BLOB = base64.b64decode(
    "GQBgACwAXwAAAJZoCQUAAAAACQRYAP8AAQABAQAAAAAAAEhBAABIwQAAAAAAAEhBAADIwAAAAAAA"
    "AMhAAABIwQAAAAAAAMhAAADIwAAAAAAAAEhBAAAAAAAAAAAAAAAAAABIwQAAAAAAAMhAAAAAAAAA"
    "AAAAAEhBAADIQAAAAAAAAAAAAADIwAAAAAAAAMjAAABIwQAAAAAAAMhAAADIQAAAAAAAAEhBAABI"
    "QQAAAAAAAMhAAABIQQAAAAAAAAAAAAAAAAAAAAAAAMjAAADIwAAAAAAAAEjBAABIwQAAAAAAAEjB"
    "AADIwAAAAAAAAAAAAADIQAAAAAAAAAAAAABIQQAAAAAAAMjAAAAAAAAAAAAAAEjBAAAAAAAAAAAA"
    "AMjAAADIQAAAAAAAAMjAAABIQQAAAAAAAEjBAADIQAAAAAAAAEjBAABIQQAAAAAAAAAAAAAAAAAA"
    "gD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAA"
    "AAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAA"
    "AAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8A"
    "AAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAA"
    "gD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAAAAAAgD8AAAAAAAAA"
    "AAAAgD8AAAAAAACAPwAAAAAAAIA/AAAAAAAAgD8AAAAAAACAPwAAAAAAAIA/AAAAAAAAgD8AAAAA"
    "AACAPwAAAAAAAIA/AAAAAAAAgD8AAAAAAACAPwAAAAAAAIA/AAAAAAAAgD8AAAAAAACAPwAAAAAA"
    "AIA/AAAAAAAAgD8AAAAAAACAPwAAAAAAAIA/AAAAAAAAgD8AAAAAAACAPwAAAAAAAIA/AAAAAAAA"
    "gD8AAAAAAACAPwAAAAAAAIA/AAAAAAAAgD8AAAAAAACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACA"
    "PwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/"
    "AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8A"
    "AIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAA"
    "gD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACA"
    "PwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/"
    "AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8A"
    "AIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AACAPwAAgD8AAIA/AAAAAAAAAAAAAAAAAACAPwAA"
    "AAAAAAAAAAAAAAAAgD8AAAAAAAAAAAAAAAAAAIA/AAAAAAAAAAAAAAAAAACAPwAAAAAAAAAAAAAA"
    "AAAAgD8AAAAAAAAAAAAAAAAAAIA/AAAAAAAAAAAAAAAAAACAPwAAAAAAAAAAAAAAAAAAgD8AAAAA"
    "AAAAAAAAAAAAAIA/AAAAAAAAAAAAAAAAAACAPwAAAAAAAAAAAAAAAAAAgD8AAAAAAAAAAAAAAAAA"
    "AIA/AAAAAAAAAAAAAAAAAACAPwAAAAAAAAAAAAAAAAAAgD8AAAAAAAAAAAAAAAAAAIA/AAAAAAAA"
    "AAAAAAAAAACAPwAAAAAAAAAAAAAAAAAAgD8AAAAAAAAAAAAAAAAAAIA/AAAAAAAAAAAAAAAAAACA"
    "PwAAAAAAAAAAAAAAAAAAgD8AAAAAAAAAAAAAAAAAAIA/AAAAAAAAAAAAAAAAAACAPwAAAAAAAAAA"
    "AAAAAAAAgD8AAAAAAAAAAAAAAAAAAIA/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABAAIAAwACAAEAAQAEAAMAAgADAAUABgADAAQABAAH"
    "AAYACAAFAAMAAwAGAAgABQAIAAkACgAGAAcABwALAAoADAAKAAsADQAIAAYABgAKAA0ADgAJAAgA"
    "CAANAA4ACQAOAA8AEAAPAA4ACgAMABEAEQANAAoAEgARAAwAEwAOAA0ADgATABAADQARABMAFAAQ"
    "ABMAEQASABUAFQATABEAEwAVABQAFgAVABIAFwAUABUAFQAWABcAGAAXABYA"
)


def decode() -> SimpleNamespace:
    """Return the base mesh channels as a plain attribute bag."""
    from fivefury.vector import Vector2, Vector3

    data = _BLOB
    off = 0

    def take(fmt):
        nonlocal off
        size = struct.calcsize("<" + fmt)
        values = struct.unpack_from("<" + fmt, data, off)
        off += size
        return values

    count, idx_count, stride = take("HHH")
    decl_flags = take("I")[0]
    decl_types = take("Q")[0]
    vbf = take("I")[0]
    render_mask, flags = take("HH")
    tex_channels = take("B")[0]
    bone_count = take("H")[0]
    tangent_count = take("H")[0]
    colours1_count = take("B")[0]

    positions = [Vector3(*take("fff")) for _ in range(count)]
    normals = [Vector3(*take("fff")) for _ in range(count)]
    tangents = [tuple(take("ffff")) for _ in range(tangent_count)]
    texcoords = []
    for _ in range(tex_channels):
        texcoords.append([Vector2(*take("ff")) for _ in range(count)])
    colours0 = [tuple(take("ffff")) for _ in range(count)]
    colours1 = [tuple(take("ffff")) for _ in range(colours1_count)]
    blend_weights = [tuple(take("ffff")) for _ in range(count)]
    blend_indices = [tuple(take("BBBB")) for _ in range(count)]
    bone_ids = [take("H")[0] for _ in range(bone_count)]
    indices = [take("H")[0] for _ in range(idx_count)]

    return SimpleNamespace(
        positions=positions, normals=normals, tangents=tangents,
        texcoords=texcoords, colours0=colours0, colours1=colours1,
        blend_weights=blend_weights, blend_indices=blend_indices,
        bone_ids=bone_ids, indices=indices,
        vertex_stride=stride, declaration_flags=decl_flags,
        declaration_types=decl_types, vertex_buffer_flags=vbf,
        render_mask=render_mask, flags=flags,
    )
