#!/bin/sh
# The packages share every file except dropcache_tuning.sh. Edit the shared files in
# 16gb/, then run this to copy them to the other packages. The tests fail if they differ.
cd "$(dirname "$0")/.." || exit 1
for package in 12gb 8gb auto; do
  mkdir -p "$package/AYNRAMSCRIPT"
  for f in 16gb/AYNRAMSCRIPT/*; do
    case $f in */dropcache_tuning.sh) continue ;; esac
    cp "$f" "$package/AYNRAMSCRIPT/"
  done
done
echo "12gb/, 8gb/ and auto/ now have the shared files of 16gb/"
