#!/bin/sh
# Answers the app.  Stands in front of the old /gp/hd2medialist program, which still gets everything else.
#   ?h3b                   {"h3b":3,"key":...}   only a page from this camera can read the key.  Also starts the program that hands out the live picture
#   ?h3b=KEY&camera/VV=%04 the camera's own answer, byte for byte
#   ?h3b=KEY&use=std       picture profile for the next time the camera is switched on, use=none: none
#   ?h3b=KEY&names         every file in DCIM, one a line: folder/name
#   ?h3b=KEY&dates=A,B     when these files were made, by the camera's clock, in seconds, how big they are, and folder/name.  dates: every film and photo,
#                          without the size.  To look up one file takes the camera 30 ms, to read the names of 300 only 1.3 s
#   ?h3b=KEY&log=...       one more line for h3b/app.txt, the app's diary; it stays %-encoded there
#   ?h3b=KEY&job=600,30,2  in 600 s record for 30 s (0: one press), then auto power off setting 2; job= : cancel
#   ?h3b=KEY&view=2        numbers for the live picture, until the camera is switched off (firmware/src/view.py), 0: the original's
#   ?h3b=KEY&look=own,4,4,2,NAME  keeps a colour look for the next starts, with these levels of fine.txt for light, sharp, noise.  The app has
#                          given it to live (POST /KEY/look) before, which has used it at once and left its tables in $D/tables.  Instead of own:
#                          same, the tables are on the card already; stock, the camera's own colours
# Every program that a script starts costs this camera 50 ms, what the shell can do itself costs nothing.
# While the camera runs only live changes it, through its memory.  A script begun late would freeze it (firmware/src/look.py).  At a start a new look first
# of all takes itself away, so a camera that does not bear it is as before the next time, and comes back by itself after half a minute
VERSION=1.7
D=/tmp/h3b
CARD=/tmp/fuse_d

ask() {
	# live knows how to talk to the camera's Wi-Fi module.  Ends with 0, or what its web server said less 400
	$D/live ask "$1"
}

answer() {
	printf 'Status: %s\nContent-type: %s\nCache-Control: no-store\n\n' "$1" "$2"
}

fail() {
	answer "$1" text/plain
	echo "$2"
	exit 0
}

size() {
	[ -f $1 ] && [ $(wc -c < $1) -eq $2 ]
}

profile() {
	p=$CARD/h3b/$1.ash
	grep -q '^# profile ' $p 2>/dev/null || fail 404 name
	if [ -f $CARD/autoexec.ash ] && ! grep -q '^# profile ' $CARD/autoexec.ash; then
		rm -f $CARD/h3b/last.ash
		mv $CARD/autoexec.ash $CARD/h3b/last.ash
	fi
	rm -f $D/use
	cat $p > $CARD/autoexec.ash && cmp -s $p $CARD/autoexec.ash || fail 500 card
}

write() {
	# $D/text becomes h3b/NAME on the card
	cat $D/text > $CARD/h3b/$1 && cmp -s $D/text $CARD/h3b/$1 || fail 500 card
}

good() {
	# are these the camera's own colour tables, complete?
	size $1 87680 && [ "$(md5sum < $1 | cut -c1-32)" = "$(sed -n 's/^md5 //p' $CARD/h3b/fine.txt 2>/dev/null)" ]
}

base() {
	# the camera's own colour tables, on the card and in memory.  They are taken from its memory while no look is in use
	h=$CARD/h3b
	[ ! -f $D/base ] || return 0
	if ! good $h/base; then
		# one at a time, or somebody reads what another one is just writing
		mkdir $D/saving 2>/dev/null || return 1
		$D/live save $D/own && good $D/own && cat $D/own > $h/base && good $h/base
		n=$?
		rmdir $D/saving
		[ $n -eq 0 ] || return 1
	fi
	cat $h/base > $D/own && good $D/own || return 1
	echo ok > $D/base
}

runs() {
	# is the program there that hands out the live picture?  It wrote down its number, and that is still its own
	p=
	x=
	read -r p 2>/dev/null < $D/pid
	[ -n "$p" ] && read -r x 2>/dev/null < /proc/$p/stat
	case "$x" in *'(live)'*) return 0 ;; esac
	return 1
}

push() {
	# firmware/src/live.c.  Only one starts it
	for i in 1 2 3; do
		! runs || return 0
		if mkdir $D/starting 2>/dev/null; then
			cat $CARD/app/live > $D/live.new && chmod 755 $D/live.new && mv -f $D/live.new $D/live
			(cd / && setsid $D/live serve $D/key < /dev/null > /dev/null 2>&1 &)
			usleep 30000
			rmdir $D/starting
		fi
		for k in 1 2 3 4 5 6 7 8; do
			! runs || return 0
			usleep 40000
		done
		rm -rf $D/starting
	done
	return 1
}

idle() {
	# not while it records.  No answer: it is not to be changed blindly
	$D/live idle camera/sx
	case $? in
	0) ;;
	9) fail 409 recording ;;
	*) fail 502 camera ;;
	esac
}

line() {
	# the first line of a file, as far as it is a name.  It is in $x then
	x=
	[ ! -s $1 ] || read -r x < $1
	x=${x%%[!a-z0-9.,-]*}
}

if [ -n "$H3B_BEGIN" ]; then
	push
	base
	exit 0
fi

if [ -n "$H3B_JOB" ]; then
	IFS=,
	set -- $H3B_JOB
	unset IFS
	sleep $1
	ask camera/SH=%01 > /dev/null
	if [ $2 -gt 0 ]; then
		sleep $2
		ask camera/SH=%00 > /dev/null
	fi
	sleep 5
	ask camera/AO=%0$3 > /dev/null
	rm -f $D/job
	exit 0
fi

case "$QUERY_STRING" in
h3b)
	push && push=1 || push=0
	# live: the look in use, look: the one for the next starts, view: the live picture's numbers in use
	line $D/key; key=$x
	line $D/job; job=$x
	line $D/view; view=${x:-0}
	line $D/use; use=$x
	if [ -z "$use" ]; then
		use=$(sed -n 's/^# profile \([a-z0-9]*\).*/\1/p' $CARD/autoexec.ash 2>/dev/null)
		# at a start without our script nobody has written which colours are in use
		[ -n "$use$view" ] && [ "$use$view" != 0 ] || rm -f $CARD/h3b/now.txt
		echo "${use:--}" > $D/use
	fi
	line $CARD/h3b/look.txt; look=$x
	line $D/look
	[ -n "$x" ] || line $CARD/h3b/now.txt
	live=$x
	[ -f $D/base ] && base=1 || base=0
	[ -n "$job" ] && now=$(date +%s) || now=0
	answer 200 application/json
	printf '{"h3b":3,"card":"%s","key":"%s","push":%s,"view":"%s","live":"%s","look":"%s","base":%s,"use":"%s","job":"%s","now":%s}\n' $VERSION "$key" $push "$view" "$live" "$look" $base "${use%-}" "$job" $now
	exit 0
	;;
h3b=*) ;;
*) exec $D/original ;;
esac

q=${QUERY_STRING#h3b=}
line $D/key
[ "${q%%&*}" = "$x" ] || fail 403 key
q=${q#*&}
case "$q" in
*[!%A-Za-z0-9/._=,-]*) fail 400 characters ;;
camera/?? | bacpac/?? | camera/??=* | bacpac/??=*)
	ask "$q" > $D/said.$$
	r=$?
	[ $r = 0 ] || { rm -f $D/said.$$; fail $((400 + r)) camera; }
	answer 200 application/octet-stream
	cat $D/said.$$
	rm -f $D/said.$$
	;;
use=none)
	rm -f $D/use
	[ ! -f $CARD/autoexec.ash ] || { rm -f $CARD/h3b/last.ash; mv $CARD/autoexec.ash $CARD/h3b/last.ash; } || fail 500 card
	answer 200 text/plain
	echo ok
	;;
use=*)
	case "${q#use=}" in *[!a-z0-9]* | '') fail 400 name ;; esac
	profile ${q#use=}
	answer 200 text/plain
	echo ok
	;;
job=*)
	j=${q#job=}
	case "$j" in
	'') ;;
	*[!0-9,]* | ,* | *,,* | *,*,*,*) fail 400 numbers ;;
	*,*,[0-3]) ;;
	*) fail 400 numbers ;;
	esac
	[ ! -f $D/job ] || { line $D/timer; kill $x 2>/dev/null; }
	rm -f $D/job
	if [ -n "$j" ]; then
		H3B_JOB=$j setsid /bin/sh $D/api < /dev/null > /dev/null 2>&1 &
		echo $! > $D/timer
		echo "$(date +%s),$j" > $D/job
	fi
	answer 200 text/plain
	echo ok
	;;
view=[0-9])
	v=${q#view=}
	[ -s $CARD/h3b/view$v.ash ] || fail 404 card
	idle
	[ "$($D/live do $CARD/h3b/view$v.ash)" -gt 100 ] 2>/dev/null || fail 500 memory
	echo $v > $D/view
	answer 200 text/plain
	echo ok
	;;
look=own,[0-8],[0-8],[0-4],[a-z]* | look=same,[0-8],[0-8],[0-4],[a-z]* | look=stock,[0-8],[0-8],[0-4],[a-z]*)
	IFS=,
	set -- ${q#look=}
	unset IFS
	case "$5$6" in *[!a-z0-9.-]*) fail 400 name ;; esac
	[ $# -eq 5 ] && [ ${#5} -le 100 ] || fail 400 name
	h=$CARD/h3b
	[ -s $h/fine.txt ] || fail 404 card
	idle
	if [ $1 = own ]; then
		size $D/tables 52608 || fail 409 new
		rm -f $h/look.ash $h/look.on $h/look.txt
		n=0
		for t in t0 t1 t3; do
			dd if=$D/tables of=$D/text bs=17536 skip=$n count=1 2>/dev/null
			write $t
			n=$((n + 1))
		done
	elif [ $1 = same ]; then
		for t in t0 t1 t3; do
			size $h/$t 17536 || fail 404 tables
		done
	fi
	echo sleep 0 > $D/text
	write good.ash
	if [ $1$2$3$4 = stock442 ]; then
		rm -f $h/look.ash $h/look.on $h/look.txt
	else
		how=$1
		[ $how != same ] || how=own
		{
			sed -n "s/^$how //p;s/^light$2 //p;s/^sharp$3 //p;s/^noise$4 //p;s/^end //p" $h/fine.txt
			printf 'echo %s > d:\\h3b\\now.txt\n' $5
		} > $D/text
		write look.on
		{
			printf 'echo sleep 0 > d:\\h3b\\look.ash\n'
			cat $h/look.on
			printf 'echo cp d:\\h3b\\look.on d:\\h3b\\look.ash > d:\\h3b\\good.ash\n'
		} > $D/text
		write look.ash
		echo $5 > $h/look.txt
		grep -q 'look\.ash' $CARD/autoexec.ash 2>/dev/null || profile plain
		# from now on the camera finds these tables when it reads its own once more
		[ -f $D/own.on ] || { $D/live do $h/own.ash > /dev/null && echo ok > $D/own.on; }
		echo $5 > $h/now.txt
	fi
	answer 200 text/plain
	echo ok
	;;
names)
	answer 200 text/plain
	cd $CARD/DCIM 2>/dev/null && printf '%s\n' */*.*
	exit 0
	;;
dates=*)
	case "$q" in *..*) fail 400 name ;; esac
	IFS=,
	set -- ${q#dates=}
	unset IFS
	answer 200 text/plain
	cd $CARD/DCIM 2>/dev/null && stat -c '%Y %s %n' "$@" 2>/dev/null
	exit 0
	;;
dates)
	answer 200 text/plain
	cd $CARD/DCIM 2>/dev/null && stat -c '%Y %n' */*.MP4 */*.JPG 2>/dev/null
	exit 0
	;;
log=*)
	f=$CARD/h3b/app.txt
	[ -d $CARD/h3b ] || fail 404 card
	[ ! -f $f ] || [ $(wc -c < $f) -lt 200000 ] || mv $f $CARD/h3b/app.old
	echo "${q#log=}" >> $f || fail 500 card
	answer 200 text/plain
	echo ok
	;;
*) fail 400 request ;;
esac
