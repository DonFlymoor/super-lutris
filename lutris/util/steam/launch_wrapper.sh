#!/bin/sh
# Written by Lutris. Steam runs a game through this script when Lutris hands the game's options to Steam:
#     launch APPID %command%
# It reads the options from APPID.sh next to it. Without that file it changes nothing, so the game still
# starts if Lutris has gone.
appid=$1
shift
options="${0%/*}/$appid.sh"
if [ -r "$options" ]; then
    . "$options"
fi
exec "$@"
