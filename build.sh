#!/usr/bin/env bash
# Construieste imaginea bootabila (se scrie cu Rufus in modul "DD Image").
# Rulare (pe Debian/Ubuntu, ca root):   sudo ./build.sh amd64     sau     sudo ./build.sh i386
# Rezultat: ./out/lite-installer-<arch>-<data>.img  (+ .sha256)
set -euo pipefail

ARCH="${1:-amd64}"
SUITE="${SUITE:-bookworm}"          # Debian 12: inca are kernel i386 si suport de securitate (LTS)
MIRROR="${MIRROR:-http://deb.debian.org/debian/}"
SECMIRROR="${SECMIRROR:-http://security.debian.org/debian-security/}"
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/var/tmp/lite-build-$ARCH}"
OUT="$HERE/out"

case "$ARCH" in
  amd64) FLAVOUR=amd64 ;;
  i386)  FLAVOUR=686-pae ;;
  *) echo "Arhitectura trebuie sa fie amd64 sau i386" >&2; exit 1 ;;
esac

[ "$(id -u)" = 0 ] || { echo "Ruleaza ca root (sudo)." >&2; exit 1; }

echo "==> Instalez uneltele de build"
apt-get update
apt-get install -y --no-install-recommends live-build debootstrap squashfs-tools xorriso \
    syslinux syslinux-common isolinux mtools dosfstools grub-pc-bin grub-efi-amd64-bin \
    grub-efi-ia32-bin ca-certificates gnupg dpkg-dev

rm -rf "$WORK"; mkdir -p "$WORK" "$OUT"
cd "$WORK"

echo "==> lb config ($SUITE / $ARCH / kernel $FLAVOUR)"
lb config \
  --distribution "$SUITE" \
  --architectures "$ARCH" \
  --linux-flavours "$FLAVOUR" \
  --archive-areas "main contrib non-free non-free-firmware" \
  --mirror-bootstrap "$MIRROR" --mirror-chroot "$MIRROR" --mirror-binary "$MIRROR" \
  --mirror-chroot-security "$SECMIRROR" --mirror-binary-security "$SECMIRROR" \
  --security true --updates true \
  --apt-recommends false \
  --debootstrap-options "--variant=minbase" \
  --debian-installer none \
  --firmware-chroot false \
  --memtest none --win32-loader false \
  --binary-images iso-hybrid \
  --bootloaders "syslinux,grub-efi" \
  --chroot-squashfs-compression-type zstd \
  --iso-application "Lite Installer" --iso-volume "LITE_INSTALLER" \
  --bootappend-live "boot=live components quiet loglevel=3 username=user hostname=lite-live"

echo "==> Aplic configuratia proprie"
cp -a "$HERE/config/." "$WORK/config/"

# --- Verific numele pachetelor in arhiva Debian; cele inexistente sunt eliminate (nu pica build-ul) ---
echo "==> Verific lista de pachete fata de arhiva $SUITE/$ARCH"
APTDIR="$(mktemp -d)"
mkdir -p "$APTDIR"/{state/lists/partial,cache/archives/partial,etc}
cat > "$APTDIR/etc/sources.list" <<EOF
deb [arch=$ARCH] $MIRROR $SUITE main contrib non-free non-free-firmware
deb [arch=$ARCH] $MIRROR $SUITE-updates main contrib non-free non-free-firmware
deb [arch=$ARCH] $SECMIRROR $SUITE-security main contrib non-free non-free-firmware
EOF
APT_OPTS=(-o Dir::Etc::sourcelist="$APTDIR/etc/sources.list" -o Dir::Etc::sourceparts=/dev/null
          -o Dir::State="$APTDIR/state" -o Dir::Cache="$APTDIR/cache" -o APT::Architecture="$ARCH"
          -o Dir::State::status=/dev/null -o Acquire::Languages=none)
apt-get "${APT_OPTS[@]}" update >/dev/null

# Pachete specifice arhitecturii (create inainte de verificare)
if [ "$ARCH" = amd64 ]; then
  printf '%s\n' grub-efi-amd64-bin grub-efi-ia32-bin intel-microcode amd64-microcode > config/package-lists/arch.list.chroot
else
  printf '%s\n' grub-efi-ia32-bin intel-microcode amd64-microcode > config/package-lists/arch.list.chroot
fi

# Editor video: primul disponibil dintre variante (avidemux nu mai exista in Debian 12)
sed -i 's/^avidemux$/alt: avidemux avidemux-qt5 avidemux-qt flowblade/' config/package-lists/base.list.chroot

# Un pachet e valid doar daca are "Candidate" instalabil (nu doar nume cunoscut)
has_pkg() {
  apt-cache "${APT_OPTS[@]}" policy "$1" 2>/dev/null | awk '/Candidate:/{print $2}' | grep -vq '^(none)$'
}
for f in "$WORK"/config/package-lists/*.list.chroot; do
  tmp="$f.new"; : > "$tmp"
  while IFS= read -r line; do
    case "$line" in
      ''|'#'*) echo "$line" >> "$tmp" ;;
      alt:*)
        chosen=""
        for c in ${line#alt:}; do if has_pkg "$c"; then chosen="$c"; break; fi; done
        if [ -n "$chosen" ]; then echo "$chosen" >> "$tmp"; echo "   alegere: $chosen"
        else echo "   ! niciun candidat disponibil din:${line#alt:}"; fi ;;
      *)
        pkg="${line%% *}"
        if has_pkg "$pkg"; then echo "$line" >> "$tmp"
        else echo "   ! pachet indisponibil in $SUITE/$ARCH, sarit: $pkg"; fi ;;
    esac
  done < "$f"
  mv "$tmp" "$f"
done
rm -rf "$APTDIR"

chmod +x config/hooks/normal/*.chroot 2>/dev/null || true
chmod 755 config/includes.chroot/usr/local/bin/* config/includes.chroot/usr/local/sbin/* 2>/dev/null || true
chmod 440 config/includes.chroot/etc/sudoers.d/* 2>/dev/null || true

echo "==> Construiesc (dureaza 15-40 min)"
lb build

ISO="$(ls -1 "$WORK"/*.iso | head -n1)"
STAMP="$(date +%Y%m%d)"
IMG="$OUT/lite-installer-$ARCH-$STAMP.img"
cp "$ISO" "$IMG"                 # ISO-ul hibrid este deja o imagine de disc bootabila BIOS + UEFI
( cd "$OUT" && sha256sum "$(basename "$IMG")" > "$(basename "$IMG").sha256" )
echo "==> GATA: $IMG"
echo "    Scrie-l cu Rufus: selecteaza fisierul, apoi in dialog alege 'Scrie in modul Imagine DD'."
