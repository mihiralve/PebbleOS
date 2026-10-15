#!/bin/bash

echo "killing exisitng wlsunset"
killall wlsunset


dim_pct=$1

echo "setting wlsunset to ${dim_pct}"
export XDG_RUNTIME_DIR=/run/user/1000
export WAYLAND_DISPLAY=wayland-0
wlsunset -l 40.477854 -L -79.958643 -g ${dim_pct} &
