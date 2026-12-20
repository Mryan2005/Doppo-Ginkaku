#!/bin/sh
# Rebuild the self-contained renderer with Node and npm, only when upgrading Three.js.
set -eu
cd "$(dirname "$0")"
out=../../plugins/software-development-framework/skills/project-map/assets
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
npm install --prefix "$temp" --ignore-scripts --no-fund --no-audit --registry=https://registry.npmjs.org three@0.180.0 esbuild@0.25.12
cp three-entry.js "$temp/entry.js"
sed '1i/* Three.js r180 and OrbitControls' "$temp/node_modules/three/LICENSE" > "$out/three.min.js"
printf '\n*/\n' >> "$out/three.min.js"
"$temp/node_modules/.bin/esbuild" "$temp/entry.js" --bundle --minify --format=iife --global-name=THREE --target=es2020 > "$temp/viewer.js"
sed 's/[[:blank:]]*$//' "$temp/viewer.js" >> "$out/three.min.js"
