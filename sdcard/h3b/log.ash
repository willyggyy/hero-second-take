echo H3B-Renew log > d:\h3b\log.txt
ver >> d:\h3b\log.txt
echo anti-blur switch >> d:\h3b\log.txt
readb 0xC062B575 >> d:\h3b\log.txt
echo anti-blur switch in use >> d:\h3b\log.txt
readb 0xC0C8B1E1 >> d:\h3b\log.txt
echo gain limit >> d:\h3b\log.txt
readw 0xC062B57C >> d:\h3b\log.txt
echo gain limit in use >> d:\h3b\log.txt
readw 0xC0C8B1E8 >> d:\h3b\log.txt
echo 1080p60 bitrate >> d:\h3b\log.txt
readl 0xC0624EFC >> d:\h3b\log.txt
echo 1080p60 Protune bitrate >> d:\h3b\log.txt
readl 0xC0624F2C >> d:\h3b\log.txt
echo sharpness, standard table 1, ISO 800 >> d:\h3b\log.txt
readl 0xC067212C >> d:\h3b\log.txt
echo sharpness, Protune table 0, ISO 100 >> d:\h3b\log.txt
readl 0xC06A706C >> d:\h3b\log.txt
echo smoothing, standard table 0, ISO 1600 >> d:\h3b\log.txt
readl 0xC06656F8 >> d:\h3b\log.txt
