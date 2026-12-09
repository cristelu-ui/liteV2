# Lite Installer – stick USB bootabil (Debian 12 minimal + instalator grafic)

Imaginea `.img` se scrie cu Rufus (modul **DD Image**), pornește un desktop minim (X + IceWM, fără compozitor) și lansează un instalator Tk pe tot ecranul (potrivit pentru touch).

## Ce face
1. **Scanează PC-ul**: RAM, CPU (64 biți / PAE), GPU, WiFi, Bluetooth, touchscreen, UEFI/BIOS, discuri. Toate câmpurile se pot corecta manual.
2. **Propune distribuții** (antiX mereu prima):
   - **antiX** – își rezolvă singur cel mai nou ISO (32/64 biți, full/base/core) de pe SourceForge, îl descarcă, afișează SHA256 și îl poate scrie pe un alt stick. Dacă nu se rezolvă, deschide pagina oficială.
   - **Debian 12 personalizat** – instalat direct de pe stick, fără internet; păstrează doar firmware-ul necesar acestui PC (dacă ceva nu e recunoscut, păstrează tot).
   - **Debian 12 (arhivă, LTS)** și **Debian 13 (doar 64 biți)** – linkuri netinst.
3. **Drivere USB automate** (`hw-usb-drivers`): la conectarea oricărui accesoriu (dongle WiFi/BT, imprimantă, cameră de acțiune, modem 3G/4G, tabletă Wacom…) instalează pachetele necesare; dacă nu e internet, așteaptă și rulează când te conectezi (buton WiFi în instalator / `hw-wifi`). Jurnal: `/var/log/hw-usb.log`.
4. **Soft inclus**: Firefox ESR (profil cu 1 proces de conținut), VLC, Audacious, gpicview, mtPaint, Avidemux + ffmpeg, PCManFM, tastatură virtuală și calibrare touch.
5. **Optimizări 2 GB RAM**: zram (zstd) + earlyoom + swapfile opțional, jurnal în RAM, fără manager de login, servicii inutile oprite, doar un manager de ferestre rămâne instalat.

## Cum obții fișierul .img
Nu poți rula `build.sh` pe Windows; ai două variante:

**A. GitHub Actions (fără Linux):** pune folderul într-un repo GitHub → Actions → *build-img* → Run workflow. Descarci artefactul `lite-installer-i386` (laptopuri vechi 32 biți) sau `-amd64`.

**B. Pe Debian/Ubuntu:** `sudo ./build.sh i386` sau `sudo ./build.sh amd64` → `out/lite-installer-<arch>-<data>.img` (+ `.sha256`). ~15–40 min, ~10 GB liberi.

Apoi în Rufus: alegi fișierul → **Scrie în modul Imagine DD**. Pornire: dezactivează Secure Boot.

## Limitări
- Nu am putut porni imaginea în acest mediu (fără root/internet pentru build), deci **scripturile sunt verificate sintactic și logica de detecție testată, dar build-ul și instalarea nu au rulat încă**. La primul build, `build.sh` elimină automat pachetele cu nume inexistente în Debian 12 și le afișează.
- Kernelul Debian 12 pe 32 biți cere CPU cu **PAE**; pentru CPU mai vechi folosește antiX.
- Debian 12 este în LTS (securitate până în 2028); Debian 13 nu mai are kernel pe 32 biți.
- Secure Boot nu e suportat; WiFi Broadcom vechi poate cere pachete suplimentare după instalare.
- Driverele USB sunt mapate pe vendor/clasă; pentru dispozitive necunoscute se instalează setul complet de firmware doar dacă dmesg raportează firmware lipsă.
- Live-ul rulează fără parolă de sudo (e un stick de instalare); sistemul instalat cere parolă.
