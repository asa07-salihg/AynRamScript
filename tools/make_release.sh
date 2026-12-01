#!/bin/sh
# Builds the zip files for a GitHub release into dist/. Each zip unpacks to a folder
# named AYNRAMSCRIPT, which is the name the launchers expect inside Download.
cd "$(dirname "$0")/.." || exit 1
version=$(sed -n 's/^VERSION=//p' 16gb/AYNRAMSCRIPT/dropcache_body.sh)
mkdir -p dist
for package in 16gb 12gb 8gb auto; do
  zip_file=$PWD/dist/AynRamScript-$version-$package.zip
  rm -f "$zip_file"
  (cd "$package" && zip -q -r -X "$zip_file" AYNRAMSCRIPT) || exit 1
  echo "$zip_file"
done
