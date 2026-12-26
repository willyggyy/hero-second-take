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
if [ ! -s $D/key ]; then
	(cat /proc/uptime /proc/stat; date; dd if=/dev/urandom bs=16 count=1) 2>/dev/null | md5sum | cut -c1-16 > $D/key
	# without our script nobody has written at this start which colours are in use
	grep -q 'live\.ash' /tmp/fuse_d/autoexec.ash 2>/dev/null || rm -f /tmp/fuse_d/h3b/now.txt
fi
sed 's/\r$//' $A/api.sh > $D/new
cmp -s $D/new $D/api || cat $D/new > $D/api
chmod 755 $D/api
grep -q " $C " /proc/mounts || mount --bind $D/api $C
