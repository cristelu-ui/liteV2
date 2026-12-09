# Sesiunea live: autologin pe tty1 -> X -> instalator. Dispare dupa instalare.
if [ -z "$DISPLAY" ] && [ "$(tty)" = /dev/tty1 ] && [ -d /run/live/medium ]; then
    startx
    echo
    echo "Serverul grafic a esuat. Jurnal: ~/.local/share/xorg/Xorg.0.log sau /var/log/Xorg.0.log"
    echo "Comenzi utile: tail -n 40 ~/.local/share/xorg/Xorg.0.log ; startx"
fi
