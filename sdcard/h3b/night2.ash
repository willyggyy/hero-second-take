# H3B-Renew 1.7 for GoPro HERO3 Black, firmware HD3.03.03.00 only
# profile night2
# Delete this file or take the card out: the camera is back to normal.
d:\h3b\bitrate.ash
d:\h3b\antiblur.ash
d:\h3b\sharp.ash
d:\h3b\detail1.ash
d:\h3b\detail2.ash
sleep 1
d:\h3b\log.ash
echo profile night2 >> d:\h3b\log.txt
d:\h3b\live.ash
d:\h3b\look.ash
t app led red_front on 200
t app led red_back on 200
t app led red_front on 200
t app led red_back on 200
t app led red_front on 200
t app led red_back on 200
t app led red_front on 200
t app led red_back on 200
t app led red_front on 200
t app led red_back on 200
t app led red_front on 200
t app led red_back on 200
# night
t app appmode photo
sleep 2
t ia2 -ae still_exp 400 256 0
sleep 30
d:\h3b\good.ash
