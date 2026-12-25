#!/bin/sh
# Starts the helper of the app.  Run by the page itself through the camera's own /gp/gpExec.
# Lives in memory only: after switching the camera off nothing of it is left.
D=/tmp/h3b
C=/usr/local/gopro/cgi-bin/hd2medialist
A=/tmp/fuse_d/app
[ -f $C ] || exit 1
umask 022
mkdir -p $D
if ! grep -q " $C " /proc/mounts; then
	cp $C $D/original
	chmod 755 $D/original
fi
[ -s $D/key ] || (cat /proc/uptime /proc/stat; date; dd if=/dev/urandom bs=16 count=1) 2>/dev/null | md5sum | cut -c1-16 > $D/key
sed 's/\r$//' $A/api.sh > $D/new
cmp -s $D/new $D/api || cat $D/new > $D/api
chmod 755 $D/api
grep -q " $C " /proc/mounts || mount --bind $D/api $C
