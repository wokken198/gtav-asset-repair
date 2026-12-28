# Minimal PyCryptodome hook: ship only the native modules used by AES-256-ECB.
#
# fivefury uses Crypto.Cipher.AES for decrypting encrypted RPF entries when
# PyCryptodome is available. The stock PyInstaller hook collects every native
# module of the package (all cipher modes, hashes, public-key and post-quantum
# code), most of which this application never touches. The pure-Python modules
# come from the normal import analysis; this hook lists only the shared
# libraries that Crypto loads at runtime through ctypes/cffi.

import os

from PyInstaller.utils.hooks import get_module_file_attribute


def _binaries(package, destination, names):
    folder = os.path.dirname(get_module_file_attribute(package))
    return [
        (os.path.join(folder, name), destination)
        for name in names
        if os.path.isfile(os.path.join(folder, name))
    ]


hiddenimports = ["Crypto.Cipher.AES"]
binaries = []
binaries += _binaries(
    "Crypto.Cipher",
    "Crypto/Cipher",
    ("_raw_aes.pyd", "_raw_aesni.pyd", "_raw_ecb.pyd"),
)
binaries += _binaries("Crypto.Util", "Crypto/Util", ("_cpuid_c.pyd",))
