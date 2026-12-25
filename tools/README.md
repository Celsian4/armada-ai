# Tools

Development scripts, not part of the installed package. Install what they need with `pip install -e ".[tools]"`.

## measure_ship_geometry.py

Writes `armada/data/ship_geometry/<hull>.toml` from the images of the Armada Vassal module: the arc lines from the
range overlay (`arcs_*.png`), the targeting points from the yellow dots of the base image (`ship_* yesFade.png`).
`ship_geometry_sources.toml` names the images and cards of each hull and holds every threshold.

The images are not ours: keep them, and the previews, outside the repository.

```
mkdir -p /tmp/vassal/images && cd /tmp/vassal
curl -sSfLO "https://obj.vassalengine.org/gls/d/c/ArmadaModule_-_4.16.1_3.7.27.vmod"
unzip -qo -j ArmadaModule_-_4.16.1_3.7.27.vmod 'images/arcs_*' 'images/ship_*Fade*' buildFile.xml -d /tmp/vassal/images

.venv/bin/python tools/measure_ship_geometry.py --images /tmp/vassal/images \
    --build-file /tmp/vassal/images/buildFile.xml --write --preview /tmp/vassal/preview
```

A hull that fails a check is reported and not written, and the exit code is 1. Look at the previews: the magenta
lines must lie on the image's arc lines, the circles on its yellow dots. The cyan box is the token as
`measurements.toml` has it.

The `yesFade` images show the ship half transparent. In the `noFade` images the ship hides most of the dots.

### Inner points: along the ship or across it

On most hulls the two front lines meet on the centre line and so do the two rear lines, at one point or at two joined
by a line along the ship. The file's `inner_points` are then `front` and `rear`. On `mc75`, `munificent` and
`starhawk` the front and rear lines of one side meet instead, off the centre line, and a line across the ship joins
the two points: `inner_points` are then `left` and `right`. The tool tells them apart by drawing the lines on: if the
front lines would meet behind the rear ones, the inner points are side by side.

### Scale: 2.37 px per mm

Both kinds of image are centred on the base and drawn at one scale.

| base | in mm | base in the base image | overlay | overlay less base |
|---|---|---|---|---|
| small | 43 x 71 | 103 x 171 | 1547 x 1615 | 1444 x 1444 |
| medium | 63 x 102 | 149 x 243 | 1593 x 1687 | 1444 x 1444 |
| large | 77.5 x 129 | 183 x 307 | 1627 x 1751 | 1444 x 1444 |

An overlay is the base plus the range ruler on both sides. The ruler is 1 ft (304.8 mm) long, so the scale is
1444 / 2 / 304.8 = 2.37 px per mm. At that scale the drawn bases are 43.5 x 72.2, 62.9 x 102.5 and 77.2 x 129.5 mm,
close to the sizes in `measurements.toml`. The differences between the three overlay sizes alone give about 2.33
(80 px for 34.5 mm, 136 px for 58 mm), but they lean on short lengths and on base sizes that are not confirmed.
