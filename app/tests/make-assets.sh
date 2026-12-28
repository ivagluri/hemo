#!/bin/sh
# Makes the picture and the video that the tests use, once. Needs ffmpeg. usage: make-assets.sh [DIR]
set -eu
dir="${1:-$(dirname "$0")/../../spike/assets}"
mkdir -p "$dir"
[ -e "$dir/picture.png" ] || ffmpeg -v error -f lavfi -i mandelbrot=size=1536x1024 -vf "select=gte(n\,40)" -frames:v 1 -pix_fmt rgb24 "$dir/picture.png"
[ -e "$dir/clip.mp4" ] || ffmpeg -v error -f lavfi -i testsrc2=size=1280x720:rate=60 -t 6 -c:v libx264 -pix_fmt yuv420p "$dir/clip.mp4"
