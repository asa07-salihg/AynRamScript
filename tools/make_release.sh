#!/bin/sh
# Builds the zip files for a GitHub release into dist/. Each zip unpacks to a folder
# named AYNRAMSCRIPT, which is the name the launchers expect inside Download.
# The version, read from the script, only goes into each zip's comment; the file names carry
# none, because the README links to releases/latest.
cd "$(dirname "$0")/.." || exit 1
version=$(sed -n 's/^VERSION=//p' 16gb/AYNRAMSCRIPT/dropcache_body.sh)
mkdir -p dist
for package in 16gb 12gb 8gb auto; do
  zip_file=$PWD/dist/AynRamScript-$package.zip      # no version in the name: README links to releases/latest
  rm -f "$zip_file"
  (cd "$package" && zip -q -r -X "$zip_file" AYNRAMSCRIPT) || exit 1
  echo "AynRamScript $version ($package) by asa07-salihg" | zip -q -z "$zip_file"   # the zip's comment
  echo "$zip_file"
done
