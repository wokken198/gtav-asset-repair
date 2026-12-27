# Sample textures

Three 256x256 badge-like DDS files (DXT5, full mip chain) drawn for this repository -
no game assets, free to use for testing.

```bash
# 1. build normal maps next to the sources (default --strength is 2.0)
gtav-asset-repair normals docs/sample --fmt DXT5

# 2. check the sample DDS files for short mip chains
gtav-asset-repair mips check docs/sample
#    mip filling works on .ytd dictionaries; these samples are loose DDS files

# 3. shrink a texture dictionary (bring your own .ytd)
gtav-asset-repair lite "D:\mods\cars" --mode cap --cap 1024 --inplace
```

The GUI does the same: drop the folder on the first page, press Generate.
