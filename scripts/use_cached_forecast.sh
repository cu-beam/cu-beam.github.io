#!/usr/bin/env bash
# Put the forecast frames of a cached region.json into assets/data/region.json if they are newer.
# The projections always come from the committed file.
set -euo pipefail
cached=$1
out=assets/data/region.json
if [[ ! -f $cached ]]; then
  echo "No cached forecast; using the committed one."
  exit 0
fi
jq -c -s '
  def grid: [.nlat, .nlon, .north, .west, .step, .tScale, .wScale];
  .[0] as $committed | .[1] as $cached
  | if ($cached | grid) == ($committed | grid) and $cached.init > $committed.init then
      $committed + {init: $cached.init,
        frames: ([$cached.frames[] | select(.kind == "forecast")]
               + [$committed.frames[] | select(.kind == "projection")])}
    else $committed end' "$out" "$cached" > "$out.tmp"
mv "$out.tmp" "$out"
echo "Forecast start: $(jq -r .init "$out")"
