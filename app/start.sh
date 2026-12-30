#!/bin/sh
# Starts the helpers of the app.  Run by the page itself through the camera's own /gp/gpExec.
# They live in memory only: after switching the camera off nothing of them is left.
# Every program that a script starts costs this camera 50 ms, what the shell can do itself costs nothing
D=/tmp/h3b
C=/usr/local/gopro/cgi-bin/hd2medialist
A=/tmp/fuse_d/app
[ -f $C ] || exit 1
umask 022
[ -d $D ] || mkdir -p $D
[ -s $D/original ] || cp $C $D/original
if [ ! -s $D/key ]; then
	IFS=- read -r a b c d e < /proc/sys/kernel/random/uuid
	[ ${#e} -eq 12 ] || e=$(cat /proc/uptime /proc/stat /proc/interrupts | md5sum | cut -c1-24)
	echo "$a$b$e" > $D/key
fi
# without the marks that a Windows editor puts at the end of each line
sed 's/\r$//' $A/api.sh > $D/new
if [ ! -s $D/api ]; then
	cat $D/new > $D/api
	chmod 755 $D/api $D/original
	mount --bind $D/api $C
elif ! cmp -s $D/new $D/api; then
	cat $D/new > $D/api
fi
# the rest goes on while the page asks its first question
H3B_BEGIN=1 setsid /bin/sh $D/api < /dev/null > /dev/null 2>&1 &
