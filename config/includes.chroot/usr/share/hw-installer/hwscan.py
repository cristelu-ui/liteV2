#!/usr/bin/env python3
"""Scanare hardware + recomandari. Fara dependinte externe (doar unelte standard: lspci, lsblk, ...)."""
import glob
import json
import os
import re
import subprocess


def run(cmd, timeout=15):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


# ----------------------------------------------------------------- scanare
def scan():
    hw = {
        "ram_mb": 0, "cpu": "necunoscut", "cores": 1, "x86_64": False, "pae": False,
        "efi": os.path.isdir("/sys/firmware/efi"),
        "gpu": [], "gpu_vendor": "necunoscut",
        "wifi": [], "wifi_vendor": "none",
        "bluetooth": False, "touch": False, "battery": False,
        "audio": [], "usb": [], "disks": [], "screen": "",
        "unknown_devices": False,
    }
    # RAM
    for line in open("/proc/meminfo"):
        if line.startswith("MemTotal:"):
            hw["ram_mb"] = int(line.split()[1]) // 1024
            break
    # CPU
    flags = ""
    cores = 0
    for line in open("/proc/cpuinfo"):
        if line.startswith("model name") and hw["cpu"] == "necunoscut":
            hw["cpu"] = line.split(":", 1)[1].strip()
        elif line.startswith("flags") and not flags:
            flags = line.split(":", 1)[1]
        elif line.startswith("processor"):
            cores += 1
    hw["cores"] = max(cores, 1)
    fl = flags.split()
    hw["x86_64"] = "lm" in fl
    hw["pae"] = "pae" in fl
    # PCI
    pci = run(["lspci", "-nn", "-k"])
    for block in re.split(r"\n(?=\S)", pci):
        head = block.splitlines()[0] if block.strip() else ""
        m = re.search(r"\[([0-9a-f]{4}):([0-9a-f]{4})\]", head)
        if not m:
            continue
        ven, dev = m.group(1), m.group(2)
        low = head.lower()
        if "vga" in low or "display controller" in low or "3d controller" in low:
            hw["gpu"].append(head.split(": ", 1)[-1])
            hw["gpu_vendor"] = {"8086": "intel", "1002": "amd", "10de": "nvidia"}.get(ven, hw["gpu_vendor"])
        elif "network controller" in low or "wireless" in low or "802.11" in low:
            hw["wifi"].append(head.split(": ", 1)[-1])
            hw["wifi_vendor"] = vendor_name(ven)
        elif "audio" in low or "multimedia audio" in low:
            hw["audio"].append(head.split(": ", 1)[-1])
        if "Kernel driver in use" not in block and any(
                k in low for k in ("network controller", "ethernet", "vga", "audio")):
            hw["unknown_devices"] = True
    # USB (wifi/bluetooth/camera)
    usb = run(["lsusb"])
    hw["usb"] = [l for l in usb.splitlines() if "root hub" not in l.lower()]
    for l in hw["usb"]:
        ll = l.lower()
        if "bluetooth" in ll:
            hw["bluetooth"] = True
        if any(k in ll for k in ("wireless", "wlan", "802.11", "wifi")) and not hw["wifi"]:
            hw["wifi"].append(l)
            m = re.search(r"ID ([0-9a-f]{4}):", l)
            if m:
                hw["wifi_vendor"] = vendor_name(m.group(1))
    if os.path.exists("/sys/class/bluetooth") and os.listdir("/sys/class/bluetooth"):
        hw["bluetooth"] = True
    if not hw["wifi"] and glob.glob("/sys/class/net/*/wireless"):
        hw["wifi"].append("interfata wireless detectata")
    # Touchscreen
    dev = open("/proc/bus/input/devices").read().lower() if os.path.exists("/proc/bus/input/devices") else ""
    hw["touch"] = any(k in dev for k in ("touchscreen", "touch screen", "elan", "wacom", "hid-multitouch", "goodix"))
    if not hw["touch"]:
        hw["touch"] = "id_input_touchscreen=1" in run(["udevadm", "info", "--export-db"]).lower()
    # Baterie
    hw["battery"] = bool(glob.glob("/sys/class/power_supply/BAT*"))
    # Ecran
    out = run(["xrandr", "--current"])
    m = re.search(r"current (\d+) x (\d+)", out)
    if m:
        hw["screen"] = f"{m.group(1)}x{m.group(2)}"
    hw["disks"] = list_disks()
    return hw


def vendor_name(ven):
    return {
        "8086": "intel", "10ec": "realtek", "168c": "atheros", "14e4": "broadcom",
        "1814": "mediatek", "14c3": "mediatek", "148f": "mediatek", "0bda": "realtek",
        "0cf3": "atheros", "11ab": "marvell", "1b4b": "marvell", "0e8d": "mediatek",
    }.get(ven.lower(), "altul")


def list_disks():
    out = run(["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,MODEL,TRAN,RM,MOUNTPOINTS,FSTYPE,LABEL"])
    try:
        data = json.loads(out)["blockdevices"]
    except Exception:
        return []
    # discul/stick-ul de pe care am pornit nu e o tinta valida
    live = run(["findmnt", "-n", "-o", "SOURCE", "/run/live/medium"]).strip()
    live_disk = ""
    if live:
        live_disk = run(["lsblk", "-n", "-o", "PKNAME", live]).strip().splitlines()[0:1]
        live_disk = live_disk[0].strip() if live_disk else ""
    res = []
    for d in data:
        if d.get("type") != "disk" or d["name"].startswith(("loop", "zram", "sr", "ram")):
            continue
        res.append({
            "name": d["name"], "dev": "/dev/" + d["name"], "size_gb": round(int(d["size"]) / 1e9, 1),
            "model": (d.get("model") or "").strip(), "tran": d.get("tran") or "",
            "removable": str(d.get("rm")) in ("1", "True", "true"),
            "is_live_usb": d["name"] == live_disk,
            "parts": [{"dev": "/dev/" + c["name"], "size_gb": round(int(c["size"]) / 1e9, 1),
                       "fstype": c.get("fstype") or "", "label": c.get("label") or ""}
                      for c in d.get("children", []) if c.get("type") == "part"],
        })
    return res


# ----------------------------------------------------------------- firmware necesar
def needed_firmware(hw):
    """Returneaza (set_pachete, sigur). sigur=False => pastram TOT firmware-ul (nu am recunoscut ceva)."""
    pk = {"firmware-linux-free"}
    sure = True
    wv = hw.get("wifi_vendor", "none")
    wifi_map = {
        "intel": ["firmware-iwlwifi"], "realtek": ["firmware-realtek"], "atheros": ["firmware-atheros"],
        "broadcom": ["firmware-brcm80211", "firmware-b43-installer"], "mediatek": ["firmware-misc-nonfree"],
        "marvell": ["firmware-libertas", "firmware-misc-nonfree"], "none": [],
    }
    if hw.get("wifi") or wv != "none":
        if wv in wifi_map:
            pk.update(wifi_map[wv])
        else:
            sure = False
    gv = hw.get("gpu_vendor", "necunoscut")
    if gv == "amd":
        pk.add("firmware-amd-graphics")
    elif gv == "nvidia":
        pk.add("firmware-misc-nonfree")
    elif gv == "necunoscut":
        sure = False
    if hw.get("bluetooth"):
        pk.update(["firmware-atheros", "firmware-realtek"] if wv in ("atheros", "realtek") else [])
    if hw.get("unknown_devices"):
        sure = False
    # sunet Intel modern
    if any("intel" in a.lower() for a in hw.get("audio", [])):
        pk.add("firmware-intel-sound")
    return pk, sure


# ----------------------------------------------------------------- recomandari
ANTIX_URL_PAGE = "https://antixlinux.com/download/"
ANTIX_RSS = "https://sourceforge.net/projects/antix-linux/rss?path=/Final"


def recommend(hw):
    """Lista ordonata de propuneri; antiX este mereu prima."""
    ram = hw["ram_mb"]
    is64 = hw["x86_64"]
    arch_tag = "x64" if is64 else "386"
    touch = hw["touch"]
    wm = "icewm"
    if ram < 1200:
        wm = "jwm"
    reasons = []
    if ram <= 2048:
        reasons.append(f"RAM {ram} MB: sistem fara compozitor, fara manager de login, zram + earlyoom")
    if touch:
        reasons.append("ecran tactil: libinput, tastatura virtuala si calibrare incluse")
    if not hw["pae"] and not is64:
        reasons.append("ATENTIE: procesorul nu are PAE; kernelul Debian 12 pe 32 biti nu va porni. Foloseste antiX (verifica kernelul non-PAE) ")

    out = []
    out.append({
        "id": "antix", "kind": "download", "title": "antiX (recomandat pentru putina memorie)",
        "detail": f"Debian 13 fara systemd, ruleaza bine sub 1 GB RAM. Varianta pentru acest PC: {arch_tag} "
                  f"({'64' if is64 else '32'} biti). Editia 'full' include IceWM/Fluxbox si aplicatii; 'base'/'core' sunt mai mici.",
        "arch": arch_tag, "editions": ["full", "base", "core"],
    })
    can_local = is64 or hw["pae"]
    if can_local:
        out.append({
            "id": "local", "kind": "install",
            "title": f"Debian 12 personalizat (de pe stick, fara internet) - {wm.upper()}",
            "detail": "Instalare imediata de pe acest stick: sistem minimal cu doar firmware-ul necesar "
                      "acestui PC, Firefox ESR, VLC, Audacious, gpicview, mtPaint, Avidemux. "
                      "Actualizari de securitate prin apt (Debian 12 LTS).",
            "wm": wm, "reasons": reasons,
        })
    out.append({
        "id": "debian12", "kind": "link", "title": "Debian 12 'bookworm' netinst (arhiva, cu LTS)",
        "detail": "Ultimul Debian cu kernel pe 32 biti; primeste securitate prin LTS. Alege IceWM/LXDE la instalare.",
        "url": f"https://cdimage.debian.org/cdimage/archive/latest-oldstable/{'amd64' if is64 else 'i386'}/iso-cd/",
    })
    if is64:
        out.append({
            "id": "debian13", "kind": "link", "title": "Debian 13 'trixie' netinst (doar 64 biti)",
            "detail": "Versiunea stabila curenta; alege doar 'standard system utilities' si instaleaza IceWM dupa.",
            "url": "https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/",
        })
    return out


def resolve_antix(arch_tag, edition):
    """Cauta pe SourceForge (RSS) cel mai nou ISO antiX pentru arhitectura/editia ceruta. Returneaza (url, nume) sau None."""
    import urllib.request
    import xml.etree.ElementTree as ET
    try:
        req = urllib.request.Request(ANTIX_RSS, headers={"User-Agent": "lite-installer"})
        data = urllib.request.urlopen(req, timeout=20).read()
        root = ET.fromstring(data)
    except Exception:
        return None
    best = None
    pat = re.compile(rf"/antiX-([0-9.]+)(?:-[A-Za-z0-9]+)?_{arch_tag}-{edition}\.iso$")
    for it in root.iter("item"):
        link = it.findtext("link") or ""
        m = pat.search(link.replace("/download", ""))
        if m:
            ver = tuple(int(x) for x in m.group(1).split(".") if x.isdigit())
            if not best or ver > best[0]:
                best = (ver, link, link.replace("/download", "").rsplit("/", 1)[-1])
    return (best[1], best[2]) if best else None


if __name__ == "__main__":
    h = scan()
    print(json.dumps(h, indent=2, ensure_ascii=False))
    print(json.dumps(recommend(h), indent=2, ensure_ascii=False))
