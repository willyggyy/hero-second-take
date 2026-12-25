#!/bin/sh
# Answers the app.  Stands in front of the old /gp/hd2medialist program, which still gets everything else.
#   ?h3b                   {"h3b":1,"key":...}   only a page from this camera can read the key
#   ?h3b=KEY&camera/VV=%04 the camera's own answer, byte for byte
#   ?h3b=KEY&use=std       picture profile for the next time the camera is switched on, use=none: none
#   ?h3b=KEY&log=...       one more line for h3b/app.txt, the app's diary; it stays %-encoded there
#   ?h3b=KEY&job=600,30,2  in 600 s record for 30 s (0: one press), then auto power off setting 2; job= : cancel
D=/tmp/h3b
CARD=/tmp/fuse_d
BP=http://10.9.9.9

pw() {
	[ -s $D/pw ] || wget -q -T 5 -O - $BP/bacpac/sd | tr -cd '!-~' | sed 's/%/%25/g;s/&/%26/g;s/+/%2B/g;s/#/%23/g' > $D/pw
	cat $D/pw
}

ask() {
	case "$1" in
	*=*) wget -q -T 5 -O - "$BP/${1%%=*}?t=$(pw)&p=${1#*=}" ;;
	*) wget -q -T 5 -O - "$BP/$1?t=$(pw)" ;;
	esac
}

answer() {
	printf 'Status: %s\nContent-type: %s\nCache-Control: no-store\n\n' "$1" "$2"
}

fail() {
	answer "$1" text/plain
	echo "$2"
	exit 0
}

if [ -n "$H3B_JOB" ]; then
	set -- $H3B_JOB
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
	rm -f $D/pw
	answer 200 application/json
	printf '{"h3b":1,"key":"%s","use":"%s","job":"%s","now":%s}\n' "$(cat $D/key)" "$(sed -n 's/^# profile \([a-z0-9]*\).*/\1/p' $CARD/autoexec.ash 2>/dev/null)" "$(cat $D/job 2>/dev/null)" "$(date +%s)"
	exit 0
	;;
h3b=*) ;;
*) exec $D/original ;;
esac

q=${QUERY_STRING#h3b=}
[ "${q%%&*}" = "$(cat $D/key)" ] || fail 403 key
q=${q#*&}
case "$q" in
*[!%A-Za-z0-9/._=,-]*) fail 400 characters ;;
camera/?? | bacpac/?? | camera/??=* | bacpac/??=*)
	answer 200 application/octet-stream
	ask "$q"
	;;
use=none)
	[ ! -f $CARD/autoexec.ash ] || { rm -f $CARD/h3b/last.ash; mv $CARD/autoexec.ash $CARD/h3b/last.ash; } || fail 500 card
	answer 200 text/plain
	echo ok
	;;
use=*)
	p=$CARD/h3b/${q#use=}.ash
	case "${q#use=}" in *[!a-z0-9]* | '') fail 400 name ;; esac
	grep -q '^# profile ' $p 2>/dev/null || fail 404 name
	if [ -f $CARD/autoexec.ash ] && ! grep -q '^# profile ' $CARD/autoexec.ash; then
		rm -f $CARD/h3b/last.ash
		mv $CARD/autoexec.ash $CARD/h3b/last.ash
	fi
	cat $p > $CARD/autoexec.ash && cmp -s $p $CARD/autoexec.ash || fail 500 card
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
	[ ! -f $D/job ] || kill $(cat $D/pid) 2>/dev/null
	rm -f $D/job
	if [ -n "$j" ]; then
		H3B_JOB=$(echo $j | tr , ' ') setsid /bin/sh $D/api < /dev/null > /dev/null 2>&1 &
		echo $! > $D/pid
		echo "$(date +%s),$j" > $D/job
	fi
	answer 200 text/plain
	echo ok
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
