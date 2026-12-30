# H3B-Renew 1.7 for GoPro HERO3 Black, firmware HD3.03.03.00 only
# profile compare
# Keeps the original picture until the camera is switched off; then the standard profile is used.
sleep 5
cp d:\h3b\std.ash d:\autoexec.ash
d:\h3b\log.ash
echo profile compare >> d:\h3b\log.txt
echo none > d:\h3b\now.txt
