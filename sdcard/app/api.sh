#!/bin/sh
# Answers the app.  Stands in front of the old /gp/hd2medialist program, which still gets everything else.
#   ?h3b                   {"h3b":1,"key":...}   only a page from this camera can read the key
#   ?h3b=KEY&camera/VV=%04 the camera's own answer, byte for byte
#   ?h3b=KEY&use=std       picture profile for the next time the camera is switched on, use=none: none
#   ?h3b=KEY&log=...       one more line for h3b/app.txt, the app's diary; it stays %-encoded there
#   ?h3b=KEY&job=600,30,2  in 600 s record for 30 s (0: one press), then auto power off setting 2; job= : cancel
#   ?h3b=KEY&view=1        size of the live picture (firmware/src/view.py), 0: the original's; until the camera is switched off.
#                          Answer: live, or restart when nobody listens
#   ?h3b=KEY&view=1,keep   from now on at every start.  The app says so when it has seen the picture
#   ?h3b=KEY&look=base     saves the camera's own colour tables once more; the first line of the answer says whether they are right
#   ?h3b=KEY&look=new      begins a new colour look (firmware/src/look.py)
#   ?h3b=KEY&put=t1.3=...  its table t1, part 3 of 0-7: 2048 bytes in base64url
#   ?h3b=KEY&look=own,4,4,2,NAME  use it, with these levels of fine.txt for light, sharp, noise.  Instead of own: same, the
#                          tables are on the card already; stock, the camera's own colours.  Answer: live, or restart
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
	cat $p > $CARD/autoexec.ash && cmp -s $p $CARD/autoexec.ash || fail 500 card
}

good() {
	# are these two the camera's own colour tables, complete?
	[ "$(cat $1 $2 2>/dev/null | md5sum | cut -c1-32)" = "$(sed -n 's/^md5 //p' $CARD/h3b/fine.txt 2>/dev/null)" ]
}

base() {
	# the script saves them as new and newh at every start.  Once they were right they stay, as base and baseh
	h=$CARD/h3b
	[ -f $D/base ] && size $h/base 87680 && size $h/baseh 17536 && return 0
	good $h/base $h/baseh || { good $h/new $h/newh && cat $h/new > $h/base && cat $h/newh > $h/baseh && good $h/base $h/baseh; } || return 1
	echo ok > $D/base
}

order() {
	# LINES for the shell of the main system (firmware/src/look.py, RECEIVER), at once.  Did it?  One script with a mistake makes the next one fail too
	t=n$$x$(date +%s)
	printf '%s\necho %s > d:\\h3b\\done.txt\n' "$1" $t > $D/todo
	cat $D/todo > $CARD/h3b/todo.ash && cmp -s $D/todo $CARD/h3b/todo.ash || fail 500 card
	n=0
	until [ "$(word done.txt)" = $t ]; do
		[ $n -lt 24 ] || return 1
		[ $((n % 8)) -gt 0 ] || SendToItron 0x48334C4B > /dev/null 2>&1
		usleep 200000
		n=$((n + 1))
	done
}

idle() {
	[ "$(ask camera/sx | dd bs=1 skip=29 count=1 2>/dev/null | tr '\001\000' r-)" != r ] || fail 409 recording
}

table() {
	# NAME FILE BLOCK: the parts that were sent, between the first and the last bytes of the camera's own table
	t=$D/up/$1
	[ -f $t.7 ] || fail 400 parts
	{
		dd if=$CARD/h3b/$2 bs=128 skip=$3 count=1
		cat $t.0 $t.1 $t.2 $t.3 $t.4 $t.5 $t.6 $t.7
		dd if=$CARD/h3b/$2 bs=128 skip=$(($3 + 129)) count=8
	} > $t 2>/dev/null
	size $t 17536 || fail 400 parts
}

word() {
	[ ! -f $CARD/h3b/$1 ] || tr -cd 'a-z0-9.-' < $CARD/h3b/$1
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
	base && base=1 || base=0
	grep -q 'view\.ash' $CARD/autoexec.ash 2>/dev/null && view=$(sed -n 's/.*view\([0-9]\)\.ash.*/\1/p' $CARD/h3b/view.ash 2>/dev/null) || view=
	tries=$(word tries.txt)
	printf '{"h3b":1,"key":"%s","use":"%s","job":"%s","now":%s,"look":"%s","live":"%s","base":%s,"view":"%s","tries":%s}\n' "$(cat $D/key)" "$(sed -n 's/^# profile \([a-z0-9]*\).*/\1/p' $CARD/autoexec.ash 2>/dev/null)" "$(cat $D/job 2>/dev/null)" "$(date +%s)" "$(word look.txt)" "$(word now.txt)" $base "$view" ${tries:-0}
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
view=[0-9] | view=[0-9],keep)
	h=$CARD/h3b
	v=$(echo ${q#view=} | cut -c1)
	[ -s $h/view$v.ash ] || fail 404 card
	case "$q" in
	*,keep)
		printf 'd:\\h3b\\view%s.ash\n' $v > $D/view
		cat $D/view > $h/view.ash && cmp -s $D/view $h/view.ash || fail 500 card
		rm -f $h/tries.txt
		how=kept
		;;
	*)
		idle
		tries=$(word tries.txt)
		echo $((${tries:-0} + 1)) > $h/tries.txt || fail 500 card
		order "d:\\h3b\\view$v.ash" && how=live || how=restart
		;;
	esac
	answer 200 text/plain
	echo $how
	;;
look=base)
	[ -s $CARD/h3b/fine.txt ] || fail 404 card
	idle
	rm -f $D/base
	base || {
		again=$(sed -n 's/^base //p' $CARD/h3b/fine.txt)
		[ ! -s $CARD/h3b/look.ash ] || again="$again
d:\\h3b\\look.ash"
		order "$again" && base
	} && how=1 || how=0
	answer 200 text/plain
	echo $how
	;;
look=new)
	rm -rf $D/up
	mkdir $D/up || fail 500 memory
	answer 200 text/plain
	echo ok
	;;
put=t[013h].[0-7]=*)
	q=${q#put=}
	f=$D/up/${q%%=*}
	[ -d $D/up ] || fail 409 new
	printf %s "${q#*=}" | tr '_-' '/+' | base64 -d > $f 2>/dev/null
	size $f 2048 || fail 400 size
	answer 200 text/plain
	echo ok
	;;
look=own,[0-8],[0-8],[0-4],[a-z]* | look=same,[0-8],[0-8],[0-4],[a-z]* | look=stock,[0-8],[0-8],[0-4],[a-z]*)
	set -- $(echo "${q#look=}" | tr , ' ')
	case "$5$6" in *[!a-z0-9.-]*) fail 400 name ;; esac
	[ $# -eq 5 ] && [ ${#5} -le 100 ] || fail 400 name
	h=$CARD/h3b
	[ -s $h/fine.txt ] || fail 404 card
	idle
	if [ $1 = own ]; then
		base || fail 404 base
		table t0 base 0
		table t1 base 137
		table t3 base 411
		table th baseh 0
		rm -f $h/look.ash $h/look.txt
		for t in t0 t1 t3 th; do
			cat $D/up/$t > $h/$t && cmp -s $D/up/$t $h/$t || fail 500 card
		done
		rm -rf $D/up
	elif [ $1 = same ]; then
		for t in t0 t1 t3 th; do
			size $h/$t 17536 || fail 404 tables
		done
	fi
	how=$1
	[ $how != same ] || how=own
	for k in $how light$2 sharp$3 noise$4 end; do
		sed -n "s/^$k //p" $h/fine.txt
	done > $D/look
	printf 'echo %s > d:\\h3b\\now.txt\n' $5 >> $D/look
	cat $D/look > $h/look.ash && cmp -s $D/look $h/look.ash || fail 500 card
	rm -f $h/now.txt
	order 'd:\h3b\look.ash' && [ "$(word now.txt)" = $5 ] && how=live || how=restart
	if [ $1$2$3$4 = stock442 ]; then
		rm -f $h/look.ash $h/look.txt
	else
		echo $5 > $h/look.txt
		grep -q 'look\.ash' $CARD/autoexec.ash 2>/dev/null || profile plain
	fi
	answer 200 text/plain
	echo $how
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
