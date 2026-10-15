#!/bin/bash
cd pebbleos
source .venv/bin/activate
export set TZ=America/New_York
pbl qemu --keep-flash-image --decoration none &

sleep 60

for i in {1..2}
do
    pebble emu-button click back --qemu
done
#pebble emu-button click select --qemu -n 2
for i in {1..2}
do
    pebble emu-button click select --qemu
done
#pebble emu-button click down --qemu -n 6
for i in {1..6}
do
    pebble emu-button click down --qemu
done
#pebble emu-button click select --qemu
for i in {1..1}
do
    pebble emu-button click select --qemu
done
#pebble emu-button click down --qemu -n 3
for i in {1..3}
do
    pebble emu-button click down --qemu
done
#pebble emu-button click select --qemu
for i in {1..1}
do
    pebble emu-button click select --qemu
done
#pebble emu-button click down --qemu
for i in {1..1}
do
    pebble emu-button click down --qemu
done
#pebble emu-button click select --qemu
for i in {1..1}
do
    pebble emu-button click select --qemu
done
#pebble emu-button click down --qemu -n 32
for i in {1..32}
do
    pebble emu-button click down --qemu
done
#pebble emu-button click select --qemu
for i in {1..1}
do
    pebble emu-button click select --qemu
done
#pebble emu-button click back --qemu -n 6
for i in {1..6}
do
    pebble emu-button click back --qemu
done


while true
do
  python3 weatherdeck-emu.py
  sleep 1800
done

touch /tmp/pebble_configured

wlsunset -l 40.477854 -L -79.958643 -g .8 &
